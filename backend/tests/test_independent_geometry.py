"""独立评测脚本与已知几何的端到端回归。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def run_script(name, *args):
    return subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / name), *map(str, args)],
                          capture_output=True, encoding="utf-8", check=False, timeout=45)


def evaluate(reference, predictions, *args):
    prediction_args = [arg for name, path in predictions.items() for arg in ("--prediction", f"{name}={path}")]
    return run_script("evaluate_geometry.py", "--reference", reference, "--reference-id", "unit-test-fixture",
                      "--unit", "m", *prediction_args, *args)


def read_report(result):
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def metrics(row):
    return tuple(row[key] for key in ("accuracy", "completeness", "f_score"))


def test_area_weighting_distinguishes_missing_extra_and_offset_surfaces(tmp_path):
    assert run_script("generate_geometry_truth_fixture.py", "--out", tmp_path).returncode == 0
    cases = {"perfect": (1, 1, 1), "missing": (1, 0.5, 2 / 3), "extra": (2 / 3, 1, 0.8),
             "mixed": (0.5, 0.5, 0.5), "shifted": (0, 0, 0)}
    inputs = {label: tmp_path / f"{label}.ply" for label in cases}
    report = read_report(evaluate(tmp_path / "reference.ply", inputs, "--already-aligned", "--samples", 50_000,
                                  "--threshold", 0.02, "--threshold", 0.12))
    assert report["reference"]["triangles"] == 10
    assert report["reference"]["surface_area"] == pytest.approx(2)
    for item in report["predictions"]:
        near, far = item["threshold_metrics"]
        assert item["sample_count"] == 50_000
        assert metrics(near) == pytest.approx(cases[item["label"]], abs=0.01)
        expected_far = (1, 1, 1) if item["label"] == "shifted" else cases[item["label"]]
        assert metrics(far) == pytest.approx(expected_far, abs=0.01)
    shifted = report["predictions"][-1]
    assert shifted["prediction_to_reference"]["median"] == pytest.approx(0.1, abs=0.001)


def test_shared_similarity_scope_and_inclusive_point_cloud_threshold(tmp_path):
    matrix = [[0, -2, 0, 10], [2, 0, 0, 0], [0, 0, 2, 3], [0, 0, 0, 1]]
    aligned = tmp_path / "alignment.json"
    aligned.write_text(json.dumps(matrix), encoding="utf-8")
    points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 2]])
    ref, base, shifted = (tmp_path / f"{label}.ply" for label in ("ref", "base", "shifted"))
    trimesh.PointCloud([[10, 0, 3], [10, 2, 3], [8, 0, 3], [10, 0, 7]]).export(ref)
    trimesh.PointCloud(points).export(base)
    trimesh.PointCloud(points + [0, 0, 0.125]).export(shifted)

    report = read_report(evaluate(ref, {"base": base, "shifted": shifted}, "--alignment", aligned,
                                  "--bounds", 7, -1, 2, 11, 3, 4, "--threshold", 0.2, "--threshold", 0.25))
    assert report["alignment"]["matrix"] == matrix and report["alignment"]["scale"] == 2
    assert report["reference"]["sample_count_before_scope"] == 4
    assert report["reference"]["sample_count"] == 3
    base_metrics, shifted_metrics = report["predictions"]
    assert base_metrics["sample_count"] == shifted_metrics["sample_count"] == 3
    assert metrics(base_metrics["threshold_metrics"][0]) == (1, 1, 1)
    assert metrics(shifted_metrics["threshold_metrics"][0]) == (0, 0, 0)
    exact_boundary = shifted_metrics["threshold_metrics"][1]
    assert metrics(exact_boundary) == (1, 1, 1)
    assert exact_boundary["accurate_count"] == exact_boundary["covered_count"] == 3


def test_glb_scene_node_transform_is_applied(tmp_path):
    mesh = trimesh.creation.box(extents=[1, 1, 1])
    scene = trimesh.Scene()
    transform = trimesh.transformations.translation_matrix([10, 20, 30])
    scene.add_geometry(mesh, transform=transform)
    scene_path, truth_path = tmp_path / "candidate.glb", tmp_path / "reference.ply"
    scene.export(scene_path)
    mesh.apply_transform(transform).export(truth_path)
    report = read_report(evaluate(truth_path, {"candidate": scene_path}, "--already-aligned",
                                  "--samples", 30_000, "--threshold", 0.08))
    assert metrics(report["predictions"][0]["threshold_metrics"][0]) == (1, 1, 1)


@pytest.mark.parametrize("axis_scale", [[2, 1, 1, 1], [-1, 1, 1, 1]])
def test_rejects_axis_scaling_and_reflection_before_evaluation(tmp_path, axis_scale):
    alignment = tmp_path / "alignment.json"
    alignment.write_text(json.dumps(np.diag(axis_scale).tolist()), encoding="utf-8")
    result = evaluate(tmp_path / "unused.ply", {"candidate": tmp_path / "candidate.ply"},
                      "--alignment", alignment, "--threshold", 0.01)
    assert result.returncode == 2
    assert "对齐仅支持统一正尺度、旋转和平移" in result.stderr
