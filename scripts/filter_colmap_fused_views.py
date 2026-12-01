"""Retain COLMAP fused points with enough distinct contributing images, preserving PLY normals."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


COLMAP_POINT_FIELDS = [f"property float {name}" for name in ("x", "y", "z", "nx", "ny", "nz")] + [
    f"property uchar {name}" for name in ("red", "green", "blue")
]
RECORD_BYTES = 27


def read_support_counts(path: Path, point_count: int) -> np.ndarray:
    raw = path.read_bytes()
    if len(raw) < 8 or (len(raw) - 8) % 4 or int.from_bytes(raw[:8], "little") != point_count:
        raise ValueError("Visibility file and PLY point count differ")
    payload = np.frombuffer(raw, dtype="<u4", offset=8)
    counts = np.empty(point_count, dtype=np.uint32)
    offset = 0
    for i in range(point_count):
        if offset >= len(payload):
            raise ValueError("Truncated visibility file")
        support = int(payload[offset])
        offset += 1 + support
        counts[i] = support
    if offset != len(payload):
        raise ValueError("Visibility records do not consume the payload exactly")
    return counts


def read_cloud_records(cloud: Path):
    with cloud.open("rb") as stream:
        header = [stream.readline().decode("ascii").strip() for _ in range(13)]
        if (header[:2] != ["ply", "format binary_little_endian 1.0"]
                or not header[2].startswith("element vertex ")
                or header[3:] != COLMAP_POINT_FIELDS + ["end_header"]):
            raise ValueError("Expected a binary COLMAP point cloud with XYZ, normals and RGB")
        count = int(header[2].split()[-1])
        points = np.fromfile(stream, dtype="u1").reshape(count, RECORD_BYTES)
    return header, points


def read_cloud_geometry(cloud: Path):
    _, points = read_cloud_records(cloud)
    fields = points[:, :24].copy().view("<f4")
    return fields[:, :3], fields[:, 3:]


def filter_cloud(cloud: Path, visibility: Path, output: Path, minimum: int) -> dict:
    if minimum < 1:
        raise ValueError("Minimum contributing images must be positive")
    header, points = read_cloud_records(cloud)
    count = len(points)
    supports = read_support_counts(visibility, count)
    keep = supports >= minimum
    kept = int(keep.sum())
    if not kept:
        raise ValueError("The support cutoff removes every point")
    header[2] = f"element vertex {kept}"
    with output.open("xb") as stream:
        stream.write(("\n".join(header) + "\n").encode("ascii"))
        stream.write(points[keep].tobytes())
    return {"input_points": count, "kept_points": kept, "minimum_images": minimum}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", type=Path, required=True)
    parser.add_argument("--visibility", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minimum", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(filter_cloud(args.cloud, args.visibility, args.output, args.minimum)))


if __name__ == "__main__":
    main()
