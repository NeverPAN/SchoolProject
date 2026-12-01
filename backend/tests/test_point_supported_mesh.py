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
    support = CloudSupport(cloud)
    distances = support.face_ratios(mesh)
    probes = np.concatenate((mesh.triangles, (mesh.triangles + np.roll(mesh.triangles, -1, axis=1)) * 0.5,
                             mesh.triangles.mean(axis=1, keepdims=True)), axis=1)
    np.testing.assert_allclose(distances, support.ratios(probes.reshape(-1, 3)).reshape(-1, 7).max(axis=1))
    larger = CloudSupport(cloud * 100).face_ratios(trimesh.Trimesh(vertices=mesh.vertices * 100, faces=mesh.faces, process=False))
    np.testing.assert_allclose(distances, larger, atol=1e-12)
    result, meta = supported_mesh(mesh, distances, 1.25)
    assert len(result.faces) == 1 and len(mesh.faces) == 2
    np.testing.assert_array_equal(result.triangles, mesh.triangles[:1])
    assert 0 < meta["retained_area_fraction"] < 1
    with pytest.raises(ValueError, match="No surface"):
        supported_mesh(mesh, np.full(2, 5.0), 1.25)


def test_component_cut_ignores_triangulation_density(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from point_supported_mesh import remove_small_components

    large = trimesh.creation.box()
    small = trimesh.creation.icosphere(subdivisions=2, radius=0.01)
    small.apply_translation([3, 0, 0])
    mesh = trimesh.util.concatenate((large, small))
    result, stats = remove_small_components(mesh, 0.001)
    assert stats["removed_components"] == 1
    assert len(small.faces) > len(large.faces) == len(result.faces)
    assert result.area == pytest.approx(large.area)


def test_directional_support_penalizes_distance_across_surface(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from point_supported_mesh import CloudSupport

    points = np.array([(x, y, 0) for x in (-1, 0, 1) for y in (-1, 0, 1)], dtype=float)
    normals = np.tile([0, 0, 1.0], (len(points), 1))
    samples = np.array([[0.1, 0, 0], [0, 0, 0.1]])
    baseline = CloudSupport(points).ratios(samples)
    directional = CloudSupport(points, normals, 3).ratios(samples)
    np.testing.assert_allclose(directional, baseline * [1, 3])
