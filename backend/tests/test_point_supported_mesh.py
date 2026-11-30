"""Exercise point-supported culling without reference scans or scene units."""
from pathlib import Path

import numpy as np
import pytest
import trimesh


def test_support_removes_unobserved_bridge_and_is_scale_invariant(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from point_supported_mesh import CloudSupport, supported_mesh

    patch = np.array([(x, y, 0) for x in np.arange(0, 1.1, 0.1) for y in np.arange(0, 1.1, 0.1)])
    cloud = np.concatenate((patch, patch + [4, 0, 0]))
    mesh = trimesh.Trimesh(vertices=[[0.1, 0.1, 0], [0.5, 0.1, 0], [0.1, 0.5, 0], [4.1, 0.1, 0]],
                           faces=[[0, 1, 2], [1, 3, 2]], process=False)
    distances = CloudSupport(cloud).face_ratios(mesh.triangles)
    larger = CloudSupport(cloud * 100).face_ratios(mesh.triangles * 100)
    np.testing.assert_allclose(distances, larger, atol=1e-12)
    result, meta = supported_mesh(mesh, distances, 1.25)
    assert len(result.faces) == 1 and len(mesh.faces) == 2
    np.testing.assert_array_equal(result.triangles, mesh.triangles[:1])
    assert 0 < meta["retained_area_fraction"] < 1
    with pytest.raises(ValueError, match="No surface"):
        supported_mesh(mesh, np.full(2, 5.0), 1.25)
