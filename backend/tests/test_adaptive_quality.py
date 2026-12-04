from pathlib import Path

import numpy as np
import pytest

from app.reconstruction.calibration import _bounded_camera, _compare_errors, _errors, _rays, _withhold
from app.reconstruction.surface_support import prefer_supported_mesh


def test_held_out_reprojection_uses_predicted_pixel_distance():
    intrinsic = np.array([[800., 0., 600.], [0., 800., 400.], [0., 0., 1.]])
    camera = intrinsic, np.zeros(4), (1200, 800)
    point = np.array([.15, .20, 4., 1.])
    poses = {}
    tracks = {7: []}
    for image, x in enumerate([0., .3, .6, 1.]):
        center = np.array([x, 0., 0.])
        pose = np.column_stack([np.eye(3), -center])
        poses[image] = pose, center, f"{image}.jpg"
        homogeneous = intrinsic @ pose @ point
        tracks[7].append((image, homogeneous[:2] / homogeneous[2]))
    results = _errors(list(_rays(poses, tracks)), poses, camera)
    assert set(results) == {1, 2}
    assert max(errors[0] for errors in results.values()) < 1e-8


def test_better_validation_error_in_enough_views_selects_candidate():
    base = {camera: [2.5] * 20 for camera in range(10)}
    selected = {camera: [.75] * 20 for camera in base}
    assert _compare_errors(base, selected, 99)["accepted"]
    regression = {**selected, 1: [3.0] * 20, 2: [3.0] * 20}
    assert not _compare_errors(base, regression, 99)["accepted"]
    assert not _compare_errors({}, {}, 99)["accepted"]


def test_optical_foldover_rejects_recalibration():
    mat = np.array([[800., 0., 600.], [0., 800., 400.], [0., 0., 1.]])
    base = mat, np.zeros(4), (1200, 800)
    assert _bounded_camera(base, base)
    folded = mat, np.array([-1., 0., 0., 0.]), (1200, 800)
    assert not _bounded_camera(folded, base)


def test_holdout_removes_both_point_and_image_links(tmp_path: Path):
    source, output = tmp_path / "input", tmp_path / "training"
    source.mkdir()
    output.mkdir()
    (source / "points3D.txt").write_text("".join(
        f"{i} 0 0 2 0 0 0 0 1 0 2 0 3 0 4 0\n" for i in range(1, 641)
    ))
    observations = " ".join(f"1 2 {i}" for i in range(1, 641))
    (source / "images.txt").write_text("".join(
        f"{i} 1 0 0 0 0 0 0 1 {i}.jpg\n{observations}\n" for i in range(1, 5)
    ))
    holdout = _withhold(source, output)
    assert len(holdout) == 80
    assert all(len(observations) == 4 for observations in holdout.values())
    for line in (output / "images.txt").read_text().splitlines()[1::2]:
        ids = [int(value) for value in line.split()[2::3]]
        assert ids.count(-1) == len(holdout)
        assert set(ids) & holdout.keys() == set()
    remaining = {int(line.split()[0]) for line in (output / "points3D.txt").read_text().splitlines()}
    assert remaining == set(range(1, 641)) - holdout.keys()
    assert len((source / "points3D.txt").read_text().splitlines()) == 640


@pytest.mark.parametrize("candidate, expected", [
    ({"coverage": .96, "unsupported_fraction": .21, "unsupported_area": 171., "area": 818.}, True),
    ({"coverage": .96, "unsupported_fraction": .50, "unsupported_area": 410., "area": 820.}, False),
    ({"coverage": .86, "unsupported_fraction": .11, "unsupported_area": 50., "area": 455.}, False),
    ({"coverage": .94, "unsupported_fraction": .21, "unsupported_area": 116., "area": 550.}, False),
])
def test_mesh_upgrade_requires_real_coverage_budget(candidate, expected):
    baseline = {"coverage": .83, "unsupported_fraction": .11, "unsupported_area": 50., "area": 455.}
    assert prefer_supported_mesh(baseline, candidate) == expected


def test_registration_and_geometric_depth_coverage_warn(tmp_path: Path):
    from app.reconstruction.observation_quality import observation_quality

    sparse = tmp_path / "sparse"
    sparse.mkdir()
    (sparse / "images.bin").write_bytes((8).to_bytes(8, "little"))
    dense = tmp_path / "dense"
    maps = dense / "stereo" / "depth_maps"
    maps.mkdir(parents=True)
    depths = np.zeros(128 * 4, dtype="<f4")
    depths[0] = np.nan
    depths[127] = -1
    depths[254] = 7
    (maps / "photo.jpg.geometric.bin").write_bytes(b"128&4&1&" + depths.tobytes())
    checks = []
    report = observation_quality(sparse, dense, 12, lambda: checks.append(True))
    assert report["registered_images"] == 8
    assert report["median_valid_depth_fraction"] == .2
    assert "仅注册 8/12" in report["warning"] and "约 20%" in report["warning"]
    assert checks == [True]


@pytest.mark.parametrize(("preset", "dense", "eligible"), [
    ("standard", True, True), ("speed", True, True), ("high", True, True),
    ("fast", True, False), ("speed_preview", True, False), ("speed", False, False),
])
def test_only_full_gpu_jobs_freeze_current_quality_policy(monkeypatch, preset, dense, eligible):
    from app.core.config import get_settings
    from app.reconstruction.pipeline import PipelineContext
    from app.reconstruction.profiles import resolve_job_config

    monkeypatch.setattr(get_settings(), "recon_use_gpu", "1")
    frozen = resolve_job_config(preset, "exhaustive", dense, True, "colmap")
    ctx = PipelineContext.__new__(PipelineContext)
    ctx.config = frozen
    assert ctx.adaptive_quality is eligible
    assert ctx.low_coverage_fusion is eligible
    assert ctx.prefer_largest_sparse_model
    ctx.config = {"resolved": {"use_gpu": True}}
    assert ctx.adaptive_quality is False
    assert ctx.low_coverage_fusion is False
    assert ctx.prefer_largest_sparse_model is False


def test_sparse_selection_prioritizes_registered_images_then_track_count(tmp_path: Path):
    from app.reconstruction.camera_model import select_sparse_model

    for name, registered, points in (("0", 5, 8500), ("1", 14, 4300), ("2", 14, 5000), ("3", 16, 0)):
        folder = tmp_path / name
        folder.mkdir()
        for filename, count in (("cameras.bin", 1), ("images.bin", registered), ("points3D.bin", points)):
            (folder / filename).write_bytes(count.to_bytes(8, "little"))
    choice, inventory = select_sparse_model(tmp_path, tmp_path / "0")
    assert choice.name == "2"
    assert [(entry["model"], entry["registered_images"]) for entry in inventory] == [("0", 5), ("1", 14), ("2", 14)]


def test_fusion_recovery_trigger_needs_enough_low_coverage_views():
    from app.reconstruction.fusion_quality import needs_fusion_recovery

    report = {"registered_images": 14, "sampled_depth_views": 12, "median_valid_depth_fraction": .26}
    assert needs_fusion_recovery(report)
    assert not needs_fusion_recovery({**report, "median_valid_depth_fraction": .30})
    assert not needs_fusion_recovery({**report, "sampled_depth_views": 2})
    assert not needs_fusion_recovery({})


def test_fusion_candidate_needs_view_support_and_keeps_baseline(tmp_path):
    from app.reconstruction.fusion_quality import compare_fusions

    def write_cloud(path, points):
        path.write_bytes((f"ply\nformat binary_little_endian 1.0\nelement vertex {len(points)}\n"
                          "property float x\nproperty float y\nproperty float z\nend_header\n").encode()
                         + points.astype("<f4").tobytes())

    def write_visibility(path, count, views):
        records = np.tile(np.array([views, *range(views)], dtype="<u4"), count)
        path.write_bytes(count.to_bytes(8, "little") + records.tobytes())

    baseline, candidate = tmp_path / "fused.ply", tmp_path / "candidate.ply"
    points = np.random.default_rng(0).random((1600, 3))
    write_cloud(baseline, points[:1000])
    write_cloud(candidate, points)
    visibility = candidate.with_suffix(".ply.vis")
    write_visibility(visibility, len(points), 3)
    assert compare_fusions(baseline, candidate, lambda: None)["accepted"]
    write_cloud(candidate, points + 5)
    assert not compare_fusions(baseline, candidate, lambda: None)["accepted"]
    write_cloud(candidate, points)
    write_visibility(visibility, len(points), 2)
    assert not compare_fusions(baseline, candidate, lambda: None)["accepted"]


def test_global_support_rejects_face_crossing_a_hole_even_when_vertices_are_supported():
    from types import SimpleNamespace

    from scipy.spatial import cKDTree
    import trimesh

    from app.reconstruction.surface_support import SurfaceCoverage

    points = np.array([[0., 0., 0.], [.1, 0., 0.], [0., .1, 0.], [2., 2., 0.]])
    mesh = trimesh.Trimesh(vertices=points, faces=[[0, 1, 2], [1, 2, 3]], process=False)
    coverage = SurfaceCoverage(points, SimpleNamespace(tree=cKDTree(points), radius=.1))
    supported = coverage.restrict_to_support_radius(mesh)
    assert len(supported.faces) == 1
    assert np.allclose(supported.area, .005)
