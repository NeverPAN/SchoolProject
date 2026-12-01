"""Reuse the untrimmed density mesh while keeping COLMAP's original trimmer."""

from __future__ import annotations

import subprocess
from pathlib import Path

from app.reconstruction.adapter import ColmapAdapter
from app.reconstruction.manifest import sha256_file


class PoissonMeshReuse:
    def __init__(self, executable: str, executable_sha256: str, engine: ColmapAdapter, raw: Path):
        if engine.version != "3.13.0" or sha256_file(executable) != executable_sha256:
            raise ValueError("Poisson 辅助工具与冻结版本不匹配")
        expected = engine.engine_identity.get("executable_sha256")
        result = subprocess.run([executable, "--version"], check=True, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
        if not expected or result.stdout.strip() != f"schoolproject-poisson-helper/1 colmap=3.13.0 engine_sha256={expected}":
            raise ValueError("Poisson 辅助工具与主引擎构建不匹配")
        self.adapter = ColmapAdapter(executable, use_gpu=False, version=engine.version)
        self.raw = raw

    def mesh(self, cloud: Path, output: Path, log: Path, cancel_check, *,
             depth: int, threads: int, trim: int) -> None:
        if not self.raw.is_file():
            # These are the COLMAP 3.13.0 main-chain reconstruction defaults.
            self.adapter.run_command(
                ["reconstruct", "--in", str(cloud), "--out", str(self.raw),
                 "--pointWeight", "1.000000", "--depth", str(depth), "--color", "32.000000",
                 "--threads", str(threads), "--density"], log, cancel_check,
            )
        self.adapter.run_command(
            ["trim", "--in", str(self.raw), "--out", str(output), "--trim", f"{trim:.6f}"], log, cancel_check,
        )
