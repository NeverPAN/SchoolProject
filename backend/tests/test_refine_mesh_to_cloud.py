"""Only move mesh vertices supported by nearby, consistently oriented samples."""
from pathlib import Path

import numpy as np


def test_plane_projection_preserves_tangent_position_and_respects_orientation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from refine_mesh_to_cloud import project_to_planes

    cloud = np.array([(x, y, 0) for x in (-1, 0, 1) for y in (-1, 0, 1)], dtype=float)
    normals = np.tile([0.0, 0.0, 1.0], (len(cloud), 1))
    vertices = np.array([[0.0, 0.0, 0.2], [0.0, 0.0, 0.2]])
    result, delta = project_to_planes(vertices, np.array([[0, 0, -1], [1, 0, 0]]), cloud, normals, 0.5)
    np.testing.assert_allclose(result, [[0, 0, 0], [0, 0, 0.2]])
    np.testing.assert_allclose(delta, [-0.2, 0])
    limited, _ = project_to_planes(vertices[:1], np.array([[0, 0, 1]]), cloud, normals, 0.01)
    assert 0 < limited[0, 2] < 0.2
