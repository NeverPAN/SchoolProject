"""Visibility evidence and disjoint scan-coverage groups on synthetic cameras."""
import json
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def visibility(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import evaluate_eth3d_visibility

    return evaluate_eth3d_visibility


def test_camera_projection_uses_fisheye_angle_and_forward_fov(visibility):
    points = np.array([[1, 0, 1], [0, 0, 2], [0, 0, -1], [2, 0, 1]], dtype=float)
    pinhole = (np.eye(3), np.zeros(3), ("PINHOLE", 200, 160, (100, 100, 100, 80)))
    fisheye = (np.eye(3), np.zeros(3), ("THIN_PRISM_FISHEYE", 200, 160, (100, 100, 100, 80, *(0,) * 8)))
    px, _, _, active = visibility.project(points, pinhole)
    fx, fy, z, raw = visibility.project(points, fisheye)
    assert px[0] == 200 and not active[0]
    assert fx[0] == pytest.approx(100 + 100 * np.pi / 4) and raw[0]
    assert fx[1] == 100 and fy[1] == 80
    assert z[2] < 0 and not raw[2]
    assert not raw[3]


def test_depth_agreement_and_conservative_foreground(visibility):
    depth = np.full((7, 15), np.inf)
    depth[3, 1] = 1
    depth[3, 5] = 1
    depth[3, 10] = 1  # Finite neighbor with a missing central depth.
    gap, margin = visibility.depth_evidence(depth, np.array([1, 5, 9, 13]), np.full(4, 3),
                                            np.array([1.01, 2, 2, 1]))
    assert (gap <= 0.02).tolist() == [True, False, False, False]
    assert (margin > 0.02).tolist() == [False, True, False, False]
    assert np.isinf(gap[-1])


def test_scan_groups_and_hits_sum_to_the_full_denominator(visibility):
    groups = visibility.classify(np.array([0, 1, 3, 2, 2, 1]), np.array([0, 1, 2, 0, 0, 0]),
                                 np.array([0, 0, 1, 2, 1, 0]))
    assert groups.tolist() == [0, 1, 2, 3, 4, 4]
    records = visibility.group_records(groups, np.array([False, True, False, False, True, False]))
    assert sum(row["scan_points"] for row in records.values()) == 6
    assert sum(row["covered"] for row in records.values()) == 2
    assert sum(row["missed"] for row in records.values()) == 4
    assert records["undetermined"]["completeness"] == 0.5


def test_reference_depth_counts_two_views_and_retains_unknown(tmp_path, visibility):
    points = np.array([[0, 0, 1], [0, 0, 2], [50, 0, 1], [0.5, 0.5, 1]], dtype=float)
    view = (np.eye(3), np.zeros(3), ("PINHOLE", 8, 8, (4, 4, 4, 4)))
    depth = np.full((8, 8), np.inf, dtype="<f4")
    depth[4, 4] = 1
    views = {}
    for name in ("a.JPG", "b.JPG"):
        depth.tofile(tmp_path / name)
        views[name] = view
    classes, summary = visibility.count_views(points, list(views), views, views, tmp_path, [0.02])
    assert classes[0].tolist() == [2, 3, 0, 4]
    assert len(summary) == 2
    assert summary[0]["inside_input_frame"] == 3
    assert summary[0]["evidence"][0]["visible"] == 1
    assert json.loads(json.dumps(summary)) == summary


def test_visible_region_fscore_keeps_unsupported_predictions_and_scopes_both_directions(visibility):
    from scipy.spatial import cKDTree

    reference = np.array([[0, 0, 0], [0.2, 0, 0], [0.21, 0, 0]])
    groups = np.array([2, 2, 0])
    prediction = np.array([[0, 0, 0], [0.21, 0, 0], [1, 0, 0]])
    threshold = 0.02
    bound = np.nextafter(threshold, np.inf)
    distances, indices = cKDTree(reference).query(prediction, distance_upper_bound=bound)
    result = visibility.score_visible_region(reference, groups, prediction, distances, indices, [threshold], bound)
    assert result["reference_count"] == result["prediction_count"] == 2
    assert result["excluded_near_unconfirmed_reference_count"] == result["unsupported_prediction_count_kept"] == 1
    row = result["thresholds"][0]
    assert row["accurate_count"] == row["covered_count"] == 1
    assert row["accuracy"] == row["completeness"] == row["f_score"] == 0.5
