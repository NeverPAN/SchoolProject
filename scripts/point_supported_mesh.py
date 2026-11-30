"""Build an experimental Poisson mesh candidate using only fused-point support."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
import trimesh


class CloudSupport:
    def __init__(self, points: np.ndarray):
        if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
            raise ValueError("Expected finite XYZ points")
        points = np.unique(points, axis=0)
        if len(points) < 9:
            raise ValueError("Expected at least nine distinct fused points")
        self.tree = cKDTree(points)
        local = self.tree.query(points, k=[9], workers=6)[0][:, 0]
        self.spacing = np.minimum(local, np.quantile(local, 0.90))

    def ratios(self, samples: np.ndarray) -> np.ndarray:
        distance, nearest = self.tree.query(samples, workers=6)
        return distance / self.spacing[nearest]

    def face_ratios(self, faces: np.ndarray) -> np.ndarray:
        """Return the maximum support ratio over vertices, edge midpoints and centroid."""
        ratios = np.empty(len(faces), dtype=np.float64)
        for start in range(0, len(faces), 50_000):
            batch = faces[start:start + 50_000]
            probes = np.concatenate((batch, (batch + np.roll(batch, -1, axis=1)) * 0.5,
                                     batch.mean(axis=1, keepdims=True)), axis=1)
            ratios[start:start + len(batch)] = self.ratios(probes.reshape(-1, 3)).reshape(-1, 7).max(axis=1)
        return ratios


def supported_mesh(mesh: trimesh.Trimesh, face_ratios: np.ndarray, radius_factor: float):
    if not np.isfinite(radius_factor) or radius_factor <= 0:
        raise ValueError("The support radius factor must be finite and positive")
    if not len(mesh.faces) or not np.isfinite(mesh.vertices).all() or mesh.area <= 0:
        raise ValueError("Expected a nonempty finite triangle mesh")
    if face_ratios.shape != (len(mesh.faces),) or not np.isfinite(face_ratios).all():
        raise ValueError("Expected one support ratio per face")
    keep = face_ratios <= radius_factor
    if not keep.any():
        raise ValueError("No surface passes the point-support filter")
    candidate = mesh.copy()
    candidate.update_faces(keep)
    candidate.remove_unreferenced_vertices()
    if candidate.area <= 0:
        raise ValueError("No positive-area surface passes the point-support filter")
    return candidate, {"input_faces": len(keep), "retained_faces": int(keep.sum()),
                       "retained_area_fraction": float(candidate.area / mesh.area), "radius_factor": radius_factor}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", type=Path, required=True)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--radius-factor", type=float, required=True)
    args = parser.parse_args()
    cloud = trimesh.load(args.cloud, process=False)
    mesh = trimesh.load(args.mesh, process=False)
    if not isinstance(cloud, trimesh.PointCloud) or not isinstance(mesh, trimesh.Trimesh):
        parser.error("Expected a fused point cloud and a triangle mesh")
    support = CloudSupport(np.asarray(cloud.vertices))
    result, diagnostics = supported_mesh(mesh, support.face_ratios(mesh.triangles), args.radius_factor)
    result.export(args.output, file_type="ply")
    print(json.dumps(diagnostics))


if __name__ == "__main__":
    main()
