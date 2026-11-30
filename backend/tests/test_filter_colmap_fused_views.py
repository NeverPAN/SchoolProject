"""Preserve exact fused point records and reject inconsistent visibility sidecars."""
from pathlib import Path
import struct

import pytest


def test_fused_view_filter_preserves_xyz_normals_and_colors(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from filter_colmap_fused_views import COLMAP_POINT_FIELDS, filter_cloud

    cloud, vis, output = (tmp_path / name for name in ("fused.ply", "fused.ply.vis", "filtered.ply"))
    header = ["ply", "format binary_little_endian 1.0", "element vertex 2", *COLMAP_POINT_FIELDS, "end_header"]
    points = [struct.pack("<6f3B", i, 2, 3, 0, 0, 1, 255, 1, i) for i in (0, 1)]
    cloud.write_bytes(("\n".join(header) + "\n").encode() + b"".join(points))
    vis.write_bytes(struct.pack("<Q6I", 2, 1, 4, 3, 2, 5, 8))
    assert filter_cloud(cloud, vis, output, 3) == {"input_points": 2, "kept_points": 1, "minimum_images": 3}
    out_header, out_points = output.read_bytes().split(b"end_header\n")
    assert b"element vertex 1\n" in out_header and out_points == points[1]
    vis.write_bytes(vis.read_bytes()[:-4])
    with pytest.raises(ValueError, match="payload"):
        filter_cloud(cloud, vis, tmp_path / "broken.ply", 3)
