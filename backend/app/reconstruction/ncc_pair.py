"""Run the optional CUDA NCC helper with the frozen COLMAP build identity."""

from __future__ import annotations

import subprocess
from pathlib import Path

from app.reconstruction.adapter import ColmapAdapter


class NccPair:
    def __init__(self, executable: str, expected_sha: str, engine: ColmapAdapter):
        self.adapter = ColmapAdapter(executable, use_gpu=True, gpu_index=engine.gpu_index)
        if self.adapter.engine_identity["executable_sha256"] != expected_sha:
            raise ValueError("NCC 辅助工具与冻结版本不匹配")
        bound = engine.engine_identity.get("executable_sha256")
        result = subprocess.run([self.adapter.colmap_bin, "--version"], check=True,
                                capture_output=True, text=True, timeout=5)
        if not bound or result.stdout.strip() != f"schoolproject-ncc-pair/1 colmap=3.13.0 engine_sha256={bound}":
            raise ValueError("NCC 辅助工具与主引擎构建不匹配")

    def estimate(self, dense: Path, log: Path, cancel, *, max_image_size: int, timeout_s: float) -> None:
        self.adapter.run_command(["reconstruct", str(dense), self.adapter.gpu_index, str(max_image_size)],
                                 log, cancel, timeout_s=timeout_s)


def validate_maps(files: list[Path]) -> None:
    """Reject malformed COLMAP depth/normal files before allowing fusion to read them."""
    channels = {"depth_maps": 1, "normal_maps": 3}
    for path in set(files):
        count = channels.get(path.parent.name)
        if count is None:
            continue
        with path.open("rb") as handle:
            prefix = handle.read(64).split(b"&", 3)
            size = handle.seek(0, 2)
        try:
            width, height, actual_count = map(int, prefix[:3])
        except ValueError as exc:
            raise ValueError(f"无效的 NCC 地图头：{path.name}") from exc
        header_size = sum(map(len, prefix[:3])) + 3
        if (len(prefix) != 4 or min(width, height) < 1 or actual_count != count
                or size != header_size + 4 * width * height * count):
            raise ValueError(f"NCC 地图尺寸或数据长度不符：{path.name}")
