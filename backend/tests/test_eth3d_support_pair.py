"""Validate paired depth and normal export and scan-point changes across stages."""
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))


def test_only_one_view_candidates_are_added_with_original_normals(scripts, tmp_path):
    from run_eth3d_support_pair import paired_maps, read_float_map, write_float_map

    before = np.array([[[2, 3, 4]]], dtype=np.float32)
    normals = np.arange(9, dtype=np.float32).reshape(3, 1, 3)
    after = before * [1, 0, 0]
    after_normals = normals * [1, 0, 0]
    failures = np.array([[[0, 0, 8]], [[0, 8, 4]]], dtype=np.uint8)
    depth, normal, counts = paired_maps(before, after, normals, after_normals, failures)
    np.testing.assert_array_equal(depth, before * [1, 1, 0])
    np.testing.assert_array_equal(normal, normals * [1, 1, 0])
    assert counts == {"valid_before": 3, "support_2": 1, "added_with_support_1": 1}
    path = tmp_path / "map.bin"
    write_float_map(path, normal)
    np.testing.assert_array_equal(read_float_map(path, 3), normal)
    after_normals[0, 0, 0] = 7
    with pytest.raises(ValueError, match="filtered normal map"):
        paired_maps(before, after, normals, after_normals, failures)


def test_tracks_new_and_lost_points_separately_after_fusion(scripts):
    from evaluate_eth3d_support_pair import paired_hits

    def hits(*values):
        return np.array([values], dtype=bool)

    baseline = {"patchmatch_depth": hits(1, 0, 0, 1), "fusion": hits(1, 0, 0, 1), "poisson": hits(1, 0, 1, 0)}
    relaxed = {"patchmatch_depth": hits(1, 1, 0, 1), "fusion": hits(0, 1, 1, 1), "poisson": hits(1, 0, 0, 1)}
    row, = paired_hits(baseline, relaxed, [0.02])
    assert row["fusion"] == {"new_hits": 2, "lost_hits": 1, "new_depth_hits_reached": 1,
                             "new_depth_hits_also_new_here": 1}
    assert row["poisson"] == {"new_hits": 1, "lost_hits": 1, "new_depth_hits_reached": 0,
                              "new_depth_hits_also_new_here": 0}
