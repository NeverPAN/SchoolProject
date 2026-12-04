"""Checks for a second fusion candidate when strict geometry is sparse."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from app.reconstruction.mesh_quality import read_binary_ply_xyz


def needs_fusion_recovery(observation: dict) -> bool:
    return (observation.get("registered_images", 0) >= 6
            and observation.get("sampled_depth_views", 0) >= 6
            and observation.get("median_valid_depth_fraction", 1.) < .30)


def prepare_recovery_workspace(dense: Path, workspace: Path, photo_maps: list[Path], check_cancel) -> None:
    (workspace / "images").symlink_to((dense / "images").resolve(), target_is_directory=True)
    if (dense / "sparse").is_dir():
        (workspace / "sparse").symlink_to((dense / "sparse").resolve(), target_is_directory=True)
    else:
        for source in dense.glob("*.bin"):
            (workspace / source.name).symlink_to(source.resolve())
    stereo = workspace / "stereo"
    for name in ("depth_maps", "normal_maps", "consistency_graphs"):
        (stereo / name).mkdir(parents=True)
    for name in ("fusion.cfg", "patch-match.cfg"):
        shutil.copy2(dense / "stereo" / name, stereo / name)
    for source in photo_maps:
        check_cancel()
        target = workspace / source.relative_to(dense)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _three_view_fraction(path: Path, point_count: int, check_cancel) -> float:
    with path.open("rb") as stream:
        if int.from_bytes(stream.read(8), "little") != point_count:
            raise ValueError("Fusion visibility count differs from the point count")
        if (path.stat().st_size - 8) % 4:
            raise ValueError("Invalid fusion visibility size")
        data = np.fromfile(stream, dtype="<u4")
    offset = supported = 0
    for i in range(point_count):
        if i % 32768 == 0:
            check_cancel()
        if offset >= len(data):
            raise ValueError("Truncated fusion visibility")
        views = int(data[offset])
        # COLMAP exports one record per fused point with unique image indices.
        supported += views >= 3
        offset += 1 + views
    if offset != len(data):
        raise ValueError("Invalid fusion visibility records")
    return supported / point_count


def compare_fusions(original: Path | None, candidate: Path, check_cancel) -> dict:
    points = read_binary_ply_xyz(candidate)
    baseline = read_binary_ply_xyz(original) if original else np.empty((0, 3))
    if not np.isfinite(points).all() or not np.isfinite(baseline).all():
        raise ValueError("Non-finite points in fusion output")
    support = _three_view_fraction(candidate.with_suffix(".ply.vis"), len(points), check_cancel)
    retained = None
    if len(baseline) >= 2:
        rng = np.random.default_rng(0)
        probes = baseline[rng.choice(len(baseline), min(30000, len(baseline)), replace=False)]
        spacing = np.median(cKDTree(baseline).query(probes, k=[2], workers=4)[0])
        check_cancel()
        distances = cKDTree(points).query(probes, workers=4)[0]
        retained = float((distances <= max(3 * spacing, 1e-9)).mean())
    accepted = (support >= .75 and len(points) * support >= max(1000, 1.25 * len(baseline))
                and (retained is None or retained >= .90))
    return {"accepted": accepted, "baseline_points": len(baseline), "candidate_points": len(points),
            "three_view_fraction": support, "baseline_points_retained": retained}
