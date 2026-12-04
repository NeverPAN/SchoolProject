"""COLMAP 命令适配层。

安全约束（指南 §7.4）：
- subprocess 参数数组调用，禁止 shell=True；
- 可执行文件路径来自配置；
- stdout/stderr 流式写入阶段日志；
- 支持取消（进程组 SIGTERM）与超时；
- 退出码 + 预期输出检查。
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from app.core.errors import AppError
from app.core.logging_setup import get_logger

logger = get_logger("colmap")

# 每个阶段完成后必须存在的输出（相对输出目录）
DEFAULT_TIMEOUT_SECONDS = 6 * 3600


class ColmapNotFoundError(AppError):
    code = "COLMAP_NOT_FOUND"
    status_code = 500


class ColmapStageError(AppError):
    code = "COLMAP_STAGE_FAILED"
    status_code = 500


class CancelledError(AppError):
    code = "CANCELLED"
    status_code = 499


class ColmapAdapter:
    def __init__(self, colmap_bin: str, use_gpu: bool, version: str = "unknown",
                 gpu_index: str = "0"):
        self.use_gpu = use_gpu
        self.version = version
        # COLMAP 默认只用 device 0；显式传 gpu_index 才能多卡并行
        # （patch_match_stereo 按图片分配到各卡，SIFT 提取/匹配同理）。
        self.gpu_index = str(gpu_index).strip() or "0"
        from app.reconstruction.manifest import sha256_file

        executable = Path(shutil.which(colmap_bin) or colmap_bin).resolve()
        binary_sha256 = sha256_file(executable) if executable.is_file() else None
        self.colmap_bin = str(executable) if binary_sha256 is not None else colmap_bin
        self.engine_identity = {
            "mode": "colmap", "version": version, "use_gpu": use_gpu,
            "gpu_index": self.gpu_index,
            "executable": str(executable),
            "executable_sha256": binary_sha256,
        }
        # 3.10+ 将 SiftExtraction/SiftMatching 选项改名为 FeatureExtraction/FeatureMatching
        self._new_option_names = _parse_major_minor(version) >= (3, 10)

    def reapply_version(self, version: str) -> None:
        """运行时探测到真实版本后刷新选项前缀（本地探测路径先建适配器再解析版本）。"""
        self.version = version
        self.engine_identity["version"] = version
        self._new_option_names = _parse_major_minor(version) >= (3, 10)

    @property
    def _extraction_prefix(self) -> str:
        return "FeatureExtraction" if self._new_option_names else "SiftExtraction"

    @property
    def _matching_prefix(self) -> str:
        return "FeatureMatching" if self._new_option_names else "SiftMatching"

    # ------------------------------------------------------------------
    # 进程执行
    # ------------------------------------------------------------------

    def run_command(
        self,
        args: list[str],
        log_file: str | Path,
        cancel_check: Callable[[], bool] | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_SECONDS,
        success_hint: str | None = None,
    ) -> None:
        """执行 COLMAP 子命令，流式记录日志，支持取消/超时。

        :param success_hint: 输出中必须出现的关键字（可选，用于更严格校验）
        """
        cmd = [self.colmap_bin, *args]
        logger.info("执行: %s", " ".join(cmd))
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)

        if cancel_check and cancel_check():
            raise CancelledError("任务已被用户取消")
        with open(log_file, "ab") as log:
            log.write(f"\n$ {' '.join(cmd)}\n".encode("utf-8"))
            log.flush()
            output_start = log.tell()
            # Logging to the file directly keeps polling independent of child output.
            try:
                proc = subprocess.Popen(
                    cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    start_new_session=(os.name == "posix"),
                )
            except FileNotFoundError as exc:
                raise ColmapNotFoundError(f"COLMAP 不可用: {self.colmap_bin}") from exc
            deadline = time.monotonic() + timeout_s
            try:
                while True:
                    if cancel_check and cancel_check():
                        raise CancelledError("任务已被用户取消")
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise ColmapStageError(f"阶段超时（>{timeout_s}s）: {args[0]}")
                    try:
                        code = proc.wait(timeout=min(0.5, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        continue
            except BaseException:
                # The callback can also raise StageCancelled or a worker timeout.
                _kill_group(proc)
                raise
        if cancel_check and cancel_check():
            raise CancelledError("任务已被用户取消")
        if code != 0:
            raise ColmapStageError(f"COLMAP 命令失败（exit={code}）: {args[0]}，详见阶段日志")
        if success_hint:
            with open(log_file, "rb") as log:
                log.seek(output_start)
                found = any(success_hint.encode("utf-8") in line for line in log)
            if not found:
                raise ColmapStageError(f"COLMAP 命令输出异常（未出现 '{success_hint}'）: {args[0]}")

    # ------------------------------------------------------------------
    # 阶段命令构建
    # ------------------------------------------------------------------

    def feature_extraction(self, db_path: Path, image_dir: Path, log_file: Path,
                           cancel_check=None, max_features: int = 8192,
                           image_list: Path | None = None) -> None:
        args = [
            "feature_extractor",
            "--database_path", str(db_path),
            "--image_path", str(image_dir),
            "--ImageReader.camera_model", "SIMPLE_RADIAL",
            f"--{self._extraction_prefix}.use_gpu", "1" if self.use_gpu else "0",
            f"--{self._extraction_prefix}.gpu_index", self.gpu_index,
            # SIFT 算法参数在所有版本均使用 SiftExtraction 前缀
            "--SiftExtraction.max_num_features", str(max_features),
        ]
        if image_list is not None:
            # 局部更新（D1）：只向既有父数据库追加新图特征，父图关键点索引保持不变
            args += ["--image_list_path", str(image_list)]
        self.run_command(args, log_file, cancel_check)

    def feature_matching(
        self, db_path: Path, matcher: str, log_file: Path, cancel_check=None
    ) -> None:
        sub = {"exhaustive": "exhaustive_matcher", "sequential": "sequential_matcher"}.get(
            matcher, "exhaustive_matcher"
        )
        args = [
            sub,
            "--database_path", str(db_path),
            f"--{self._matching_prefix}.use_gpu", "1" if self.use_gpu else "0",
            f"--{self._matching_prefix}.gpu_index", self.gpu_index,
        ]
        if sub == "sequential_matcher":
            args += ["--SequentialMatching.overlap", "10", "--SequentialMatching.quadratic_overlap", "1"]
        self.run_command(args, log_file, cancel_check)

    def matches_importer(self, db_path: Path, match_list: Path, log_file: Path,
                         cancel_check=None) -> None:
        """阶段 D1：按显式配对列表做特征匹配 + 几何验证（新增照片 × 父照片）。"""
        args = [
            "matches_importer",
            "--database_path", str(db_path),
            "--match_list_path", str(match_list),
            "--match_type", "pairs",
            f"--{self._matching_prefix}.use_gpu", "1" if self.use_gpu else "0",
            f"--{self._matching_prefix}.gpu_index", self.gpu_index,
        ]
        self.run_command(args, log_file, cancel_check)

    def image_registrator(self, db_path: Path, input_model: Path, output_model: Path,
                          log_file: Path, cancel_check=None) -> None:
        """阶段 D1：把数据库中未注册的照片注册到既有稀疏模型（保持原位姿不变）。"""
        output_model.mkdir(parents=True, exist_ok=True)
        args = [
            "image_registrator",
            "--database_path", str(db_path),
            "--input_path", str(input_model),
            "--output_path", str(output_model),
        ]
        self.run_command(args, log_file, cancel_check)

    def sparse_mapping(self, db_path: Path, image_dir: Path, out_dir: Path, log_file: Path, cancel_check=None,
                       *, num_threads: int = -1) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        args = [
            "mapper",
            "--database_path", str(db_path),
            "--image_path", str(image_dir),
            "--output_path", str(out_dir),
        ]
        if num_threads != -1:
            args.extend(["--Mapper.num_threads", str(num_threads)])
        self.run_command(args, log_file, cancel_check)
        model_dir = out_dir / "0"
        if not (model_dir / "cameras.bin").is_file():
            # COLMAP 3.7 可能输出到不同子目录编号
            candidates = sorted(p for p in out_dir.iterdir() if (p / "cameras.bin").is_file())
            if not candidates:
                raise ColmapStageError("稀疏重建未产出任何模型（相机注册可能全部失败）")
            model_dir = candidates[0]
        return model_dir

    def undistort(self, image_dir: Path, sparse_dir: Path, out_dir: Path, log_file: Path, cancel_check=None) -> None:
        # 注意：不预创建 out_dir，COLMAP 内部使用 std::filesystem 创建目录，
        # 预创建的空目录在某些场景会触发 create_directories 异常
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        args = [
            "image_undistorter",
            "--image_path", str(image_dir),
            "--input_path", str(sparse_dir),
            "--output_path", str(out_dir),
            "--output_type", "COLMAP",
        ]
        self.run_command(args, log_file, cancel_check)

    def dense_stereo(self, dense_dir: Path, log_file: Path, cancel_check=None, max_image_size: int = -1,
                     num_iterations: int = 5, *, geometric: bool = True,
                     minimum_consistent_views: int | None = None,
                     timeout_s: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        args = [
            "patch_match_stereo",
            "--workspace_path", str(dense_dir),
            "--workspace_format", "COLMAP",
            "--PatchMatchStereo.geom_consistency", "true" if geometric else "false",
            "--PatchMatchStereo.max_image_size", str(max_image_size),
            "--PatchMatchStereo.gpu_index", self.gpu_index,
            "--PatchMatchStereo.num_iterations", str(num_iterations),
        ]
        if not geometric:
            # Match the initial pass of the native geometric controller.
            args += ["--PatchMatchStereo.filter", "false"]
        if minimum_consistent_views is not None:
            args += ["--PatchMatchStereo.filter_min_num_consistent", str(minimum_consistent_views)]
        self.run_command(args, log_file, cancel_check, timeout_s=timeout_s)

    def stereo_fusion(self, dense_dir: Path, out_ply: Path, log_file: Path,
                      cancel_check=None, max_image_size: int = -1, num_threads: int = -1, *,
                      minimum_pixels: int | None = None) -> None:
        out_ply.parent.mkdir(parents=True, exist_ok=True)
        args = [
            "stereo_fusion",
            "--workspace_path", str(dense_dir),
            "--workspace_format", "COLMAP",
            "--input_type", "geometric",
            "--StereoFusion.max_image_size", str(max_image_size),
            "--StereoFusion.num_threads", str(num_threads),
            "--output_path", str(out_ply),
        ]
        if minimum_pixels is not None:
            args += ["--StereoFusion.min_num_pixels", str(minimum_pixels)]
        self.run_command(args, log_file, cancel_check)

    def poisson_meshing(self, in_ply: Path, out_ply: Path, log_file: Path,
                        cancel_check=None, quality: int = 10, num_threads: int = 4,
                        trim: int = 10) -> None:
        out_ply.parent.mkdir(parents=True, exist_ok=True)
        args = [
            "poisson_mesher",
            "--input_path", str(in_ply),
            "--output_path", str(out_ply),
            "--PoissonMeshing.depth", str(quality),
            "--PoissonMeshing.num_threads", str(num_threads),
            # trim 越小保留越多近边界/上部网格；过小会增加无支撑外插，由质量门槛裁定
            "--PoissonMeshing.trim", str(trim),
        ]
        self.run_command(args, log_file, cancel_check)


def _kill_group(proc: subprocess.Popen) -> None:
    """Terminate the process group even if its leader exits before its children."""
    if os.name != "posix":
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        return

    # start_new_session makes the leader's PID the PGID. getpgid(pid) stops
    # working after the leader exits, even when descendants remain alive.
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        proc.wait()
        return
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        proc.poll()
        try:
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait()


def get_colmap_version(colmap_bin: str) -> str | None:
    """获取 COLMAP 版本串（3.13 起不支持 --version，改用 help）。"""
    import re

    for args in (["--version"], ["help"]):
        try:
            out = subprocess.run(
                [colmap_bin, *args], capture_output=True, text=True, timeout=20
            )
            first = (out.stdout or out.stderr).strip().splitlines()
            if first and "COLMAP" in first[0]:
                return first[0].strip()
        except Exception:
            continue
    return None


def _parse_major_minor(version: str) -> tuple[int, int]:
    m = re.search(r"COLMAP\s+(\d+)\.(\d+)", version or "")
    if not m:
        return (0, 0)
    return (int(m.group(1)), int(m.group(2)))


def colmap_has_cuda(colmap_bin: str) -> bool:
    try:
        out = subprocess.run([colmap_bin, "-h"], capture_output=True, text=True, timeout=20)
        return bool(re.search(r"\bwith CUDA\b", out.stdout + out.stderr, re.IGNORECASE))
    except Exception:
        return False
