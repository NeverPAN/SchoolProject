"""Regressions for frozen-coordinate depth backprojection and stage accounting."""
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import evaluate_eth3d_stages

    return evaluate_eth3d_stages


def test_backprojection_scales_intrinsics_and_uses_fusion_pixel_indices(audit):
    depth = np.array([[np.nan, 2, -1], [0, np.inf, 4]], dtype=np.float32)
    camera = (6, 4, 4, 6, 2, 2)
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    translation = np.array([1, 2, 3])
    alignment = np.diag([0.5, 0.5, 0.5, 1.0])
    alignment[0, 3] = 1
    points = audit.unproject_geometric_depth(depth, camera, rotation, translation, alignment)
    np.testing.assert_allclose(points, [[-1 / 3, 0.5, -0.5], [0, -0.5, 0.5]])


def test_transitions_track_losses_gains_and_partition_final_misses(audit):
    patterns = np.array([[d, f, m] for d in (False, True) for f in (False, True) for m in (False, True)])
    depth, fusion, mesh = (column[None, :] for column in patterns.T)
    row, = audit.transitions(depth, fusion, mesh, [0.02])
    assert row["depth_to_fusion"] == row["fusion_to_mesh"] == {"lost": 2, "gained": 2}
    assert row["mesh_missed"] == {"total": 4, "uncovered_by_every_stage": 1,
                                  "covered_in_depth_only": 1, "covered_in_fusion": 2}


def test_error_summary_keeps_missing_points_in_capped_mean(audit):
    stats = audit.distance_errors(np.array([0.01, 0.03, np.inf]), 0.1)
    assert stats["within_limit_count"] == 2 and stats["outside_limit_count"] == 1
    assert stats["median_within_limit_m"] == pytest.approx(0.02)
    assert stats["p95_within_limit_m"] == pytest.approx(0.029)
    assert stats["mean_capped_at_limit_m"] == pytest.approx(0.14 / 3)
