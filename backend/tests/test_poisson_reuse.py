from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.reconstruction import poisson
from app.reconstruction.manifest import sha256_file


def test_frozen_helper_reuses_only_one_density_solve(tmp_path, monkeypatch):
    tool = tmp_path / "helper"
    tool.write_bytes(b"test-helper")
    engine = SimpleNamespace(version="COLMAP 3.13.0 -- Structure-from-Motion and Multi-View Stereo",
                             engine_identity={"executable_sha256": "main"})
    calls = []

    class Helper:
        def __init__(self, *args, **kwargs):
            pass

        def run_command(self, argv, log, cancel_check):
            calls.append(argv)
            if argv[0] == "reconstruct":
                raw.write_bytes(b"density")

    monkeypatch.setattr(poisson, "ColmapAdapter", Helper)
    monkeypatch.setattr(poisson.subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(stdout="schoolproject-poisson-helper/1 colmap=3.13.0 engine_sha256=main\n"))
    raw = tmp_path / "density.ply"
    reuse = poisson.PoissonMeshReuse(str(tool), sha256_file(tool), engine, raw)
    for trim in (10, 9):
        reuse.mesh(tmp_path / "input.ply", tmp_path / f"out-{trim}.ply", tmp_path / "log",
                   lambda: False, depth=10, threads=4, trim=trim)
    assert [c[0] for c in calls] == ["reconstruct", "trim", "trim"]
    assert all(call[2] == str(raw) for call in calls[1:])
    assert [call[-1] for call in calls[1:]] == ["10.000000", "9.000000"]

    mismatched_engine = SimpleNamespace(version=engine.version, engine_identity={"executable_sha256": "different"})
    with pytest.raises(ValueError, match="主引擎构建不匹配"):
        poisson.PoissonMeshReuse(str(tool), sha256_file(tool), mismatched_engine, raw)

    tool.write_bytes(b"changed")
    with pytest.raises(ValueError, match="冻结版本"):
        poisson.PoissonMeshReuse(str(tool), "wrong-digest", engine, raw)
