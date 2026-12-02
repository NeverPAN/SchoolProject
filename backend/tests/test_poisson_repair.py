import numpy as np
import pytest
import trimesh

from app.reconstruction.poisson_repair import repair_nonfinite_poisson_mesh


def _write_mesh(path, vertices, faces):
    header = (
        "ply\nformat binary_little_endian 1.0\ncomment COLMAP fixture\n"
        f"element vertex {len(vertices)}\n"
        "property float x\nproperty float y\nproperty float z\nproperty float value\nproperty uchar red\n"
        f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n"
    )
    vertex_dtype = [(key, "<f4") for key in ("x", "y", "z", "value")] + [("red", "u1")]
    vertex_table = np.array(vertices, dtype=vertex_dtype)
    face_table = np.array([(3, face) for face in faces], dtype=[("n", "u1"), ("v", "<i4", (3,))])
    path.write_bytes(header.encode("ascii") + vertex_table.tobytes() + face_table.tobytes())
    return vertex_table


def test_preserves_finite_triangles_and_vertex_attributes(tmp_path):
    path = tmp_path / "mesh.ply"
    vertices = [(0, 0, 0, 5, 10), (np.nan, 0, 0, 4, 20), (1, 0, 0, 3, 30),
                (0, 1, 0, 2, 40), (0, 0, np.inf, 1, 50), (0, 0, 1, 0, 60)]
    faces = [(0, 2, 3), (0, 1, 2), (2, 4, 5), (5, 3, 2)]
    original = _write_mesh(path, vertices, faces)

    assert repair_nonfinite_poisson_mesh(path) == {"removed_vertices": 2, "removed_faces": 2}
    header, body = path.read_bytes().split(b"end_header\n", 1)
    assert b"comment COLMAP fixture\n" in header
    assert b"element vertex 4\n" in header
    assert b"element face 2\n" in header
    assert body.startswith(original[[0, 2, 3, 5]].tobytes())
    repaired = trimesh.load_mesh(path, process=False)
    np.testing.assert_array_equal(repaired.faces, [[0, 1, 2], [3, 2, 1]])
    assert np.isfinite(repaired.triangles).all()


def test_finite_mesh_is_byte_identical(tmp_path):
    path = tmp_path / "mesh.ply"
    _write_mesh(path, [(0, 0, 0, 1, 2), (1, 0, 0, 2, 3), (0, 1, 0, 3, 4)], [(0, 1, 2)])
    before = path.read_bytes()
    assert repair_nonfinite_poisson_mesh(path) is None
    assert path.read_bytes() == before


def test_no_finite_triangle_raises_without_rewriting(tmp_path):
    path = tmp_path / "mesh.ply"
    _write_mesh(path, [(0, 0, 0, 1, 2), (1, 0, np.inf, 2, 3), (0, 1, 0, 3, 4)], [(0, 1, 2)])
    before = path.read_bytes()
    with pytest.raises(ValueError, match="没有坐标有限的三角面"):
        repair_nonfinite_poisson_mesh(path)
    assert path.read_bytes() == before


def test_nonfinite_alternative_is_rejected_without_rewriting(tmp_path):
    path = tmp_path / "mesh.ply"
    _write_mesh(path, [(0, 0, 0, 1, 2), (0, 0, np.nan, 2, 3), (1, 0, 0, 3, 4), (0, 1, 0, 3, 4)],
                [(0, 1, 2), (0, 2, 3)])
    before = path.read_bytes()
    with pytest.raises(ValueError, match="候选网格含非有限顶点"):
        repair_nonfinite_poisson_mesh(path, allow_repair=False)
    assert path.read_bytes() == before
