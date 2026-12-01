"""Check attribution with overlapping rejection conditions and exact same-sweep depths."""
from pathlib import Path

import numpy as np
import pytest


def test_one_rule_relaxation_requires_enough_passing_sources(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from evaluate_eth3d_filter import read_failures, same_sweep_masks

    before = np.array([[12, 13, 14, 15, 16, 17, 0]], dtype=np.float32)
    after = np.array([[12, 0, 0, 0, 0, 0, 0]], dtype=np.float32)
    reasons = np.array([[[0, 0, 4, 2, 9, 8, 0]],
                        [[0, 1, 4, 0, 4, 8, 0]],
                        [[0, 8, 0, 2, 2, 0, 0]]], dtype=np.uint8)
    path = tmp_path / "view.failures.bin"
    path.write_bytes(b"7&1&3&" + reasons.tobytes())
    valid, kept, rescued = same_sweep_masks(before, after, read_failures(path))
    assert np.flatnonzero(valid).tolist() == [0, 1, 2, 3, 4, 5]
    assert np.flatnonzero(kept).tolist() == [0]
    assert {rule: np.flatnonzero(mask).tolist() for rule, mask in rescued.items()} == {
        "triangulation_angle": [1], "surface_incidence": [3], "photometric_probability": [2],
        "geometric_reprojection": [1, 5], "minimum_support_two_to_one": [1, 2, 3, 5],
    }
    after[0, 0] += 1
    with pytest.raises(ValueError, match="do not reproduce"):
        same_sweep_masks(before, after, reasons)
