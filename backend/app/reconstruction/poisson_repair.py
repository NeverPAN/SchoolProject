"""Remove triangles with undefined coordinates from a COLMAP Poisson mesh."""

from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO

import numpy as np


_PLY_SCALARS = {
    b"float": "<f4", b"double": "<f8", b"char": "i1", b"uchar": "u1",
    b"short": "<i2", b"ushort": "<u2", b"int": "<i4", b"uint": "<u4",
}
_TRIANGLES = np.dtype([("size", "u1"), ("indices", "<i4", (3,))])


def _read_layout(stream: BinaryIO):
    header = []
    remaining = 65536
    while remaining > 0:
        line = stream.readline(remaining)
        if not line:
            return None
        header.append(line)
        remaining -= len(line)
        if line.strip() == b"end_header":
            break
    else:
        return None

    if [line.split() for line in header[:2]] != [[b"ply"], [b"format", b"binary_little_endian", b"1.0"]]:
        return None
    directives = [(row, line.split()) for row, line in enumerate(header)
                  if line.startswith((b"element ", b"property "))]
    elements = [(i, row, fields) for i, (row, fields) in enumerate(directives) if fields[0] == b"element"]
    if len(elements) != 2 or [fields[:2] for _, _, fields in elements] != [[b"element", b"vertex"], [b"element", b"face"]]:
        return None
    (_, vertex_row, vertex_fields), (face_pos, face_row, face_fields) = elements
    face_properties = [fields for _, fields in directives[face_pos + 1:]]
    if face_properties != [[b"property", b"list", b"uchar", b"int", b"vertex_indices"]]:
        return None
    try:
        n_vertices, n_faces = int(vertex_fields[2]), int(face_fields[2])
        dtype = np.dtype([(name.decode("ascii"), _PLY_SCALARS[kind]) for _, (_, kind, name) in directives[1:face_pos]])
    except (IndexError, KeyError, TypeError, ValueError):
        return None
    if min(n_vertices, n_faces) < 1 or not {"x", "y", "z"}.issubset(dtype.names or ()):
        return None
    return header, vertex_row, face_row, n_vertices, n_faces, dtype


def repair_nonfinite_poisson_mesh(path: Path, *, allow_repair: bool = True) -> dict[str, int] | None:
    """Keep valid triangle order, winding and vertex attributes. Rewrite only on repair."""
    with path.open("rb") as stream:
        layout = _read_layout(stream)
        if layout is None:
            return None
        header, vertex_row, face_row, n_vertices, n_faces, dtype = layout
        vertices = np.fromfile(stream, dtype=dtype, count=n_vertices)
        if len(vertices) != n_vertices:
            raise ValueError("Poisson 网格顶点表不完整")
        finite = np.isfinite(vertices["x"]) & np.isfinite(vertices["y"]) & np.isfinite(vertices["z"])
        if finite.all():
            return None
        if not allow_repair:
            raise ValueError("Poisson 候选网格含非有限顶点")
        faces = np.fromfile(stream, dtype=_TRIANGLES, count=n_faces)
        if len(faces) != n_faces or stream.read(1) or not (faces["size"] == 3).all():
            raise ValueError("Poisson 网格三角面表不完整")

    indices = faces["indices"]
    if indices.min() < 0 or indices.max() >= n_vertices:
        raise ValueError("Poisson 网格三角面索引越界")
    kept = faces[finite[indices].all(axis=1)]
    if not len(kept):
        raise ValueError("Poisson 网格没有坐标有限的三角面")
    kept["indices"] = (np.cumsum(finite, dtype=np.int32) - 1)[kept["indices"]]
    good_vertices = vertices[finite]
    header[vertex_row] = f"element vertex {len(good_vertices)}\n".encode("ascii")
    header[face_row] = f"element face {len(kept)}\n".encode("ascii")
    temporary = None
    try:
        with NamedTemporaryFile(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(b"".join(header))
            good_vertices.tofile(stream)
            kept.tofile(stream)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {"removed_vertices": n_vertices - len(good_vertices), "removed_faces": n_faces - len(kept)}
