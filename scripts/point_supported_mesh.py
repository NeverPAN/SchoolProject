"""Build an experimental Poisson mesh candidate using only fused-point support."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
import trimesh


class CloudSupport:
    def __init__(self, points: np.ndarray, normals: np.ndarray | None = None, normal_weight: float = 1):
        if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
            raise ValueError("Expected finite XYZ points")
        if not np.isfinite(normal_weight) or normal_weight < 1:
            raise ValueError("Normal weight must be finite and at least one")
        if normals is not None and (normals.shape != points.shape or not np.isfinite(normals).all()):
            raise ValueError("Expected one finite normal per fused point")
        self.normals = None
        if normal_weight > 1:
            if normals is None:
                raise ValueError("A directional distance requires fused normals")
            points, unique = np.unique(points, axis=0, return_index=True)
            normals = normals[unique]
            norm = np.linalg.norm(normals, axis=1)
            self.normals = normals / np.where(norm > 0, norm, 1)[:, None]
        else:
            points = np.unique(points, axis=0)
        if len(points) < 9:
            raise ValueError("Expected at least nine distinct fused points")
        self.tree = cKDTree(points)
        local = self.tree.query(points, k=[9], workers=6)[0][:, 0]
        self.spacing = np.minimum(local, np.quantile(local, 0.90))
        self.normal_weight_sq_adjustment = normal_weight**2 - 1

    def ratios(self, samples: np.ndarray) -> np.ndarray:
        distance, nearest = self.tree.query(samples, workers=6)
        if self.normals is not None:
            normal_offset = np.einsum("ij,ij->i", samples - self.tree.data[nearest], self.normals[nearest])
            distance = np.sqrt(distance**2 + self.normal_weight_sq_adjustment * normal_offset**2)
        return distance / self.spacing[nearest]

    def face_ratios(self, mesh: trimesh.Trimesh) -> np.ndarray:
        """Evaluate each shared vertex and edge midpoint once, then take face maxima."""
        vertex_ratio = self.ratios(mesh.vertices)
        midpoint_ratio = self.ratios(mesh.vertices[mesh.edges_unique].mean(axis=1))
        center_ratio = self.ratios(mesh.triangles_center)
        return np.maximum.reduce((vertex_ratio[mesh.faces].max(axis=1),
                                  midpoint_ratio[mesh.faces_unique_edges].max(axis=1), center_ratio))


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


def remove_small_components(mesh: trimesh.Trimesh, area_fraction: float):
    """Drop small edge-connected surface islands using area rather than face count."""
    if not np.isfinite(area_fraction) or not 0 < area_fraction < 1 or mesh.area <= 0:
        raise ValueError("Component cutoff must be a positive fraction of a nonempty mesh")
    components = trimesh.graph.connected_component_labels(mesh.face_adjacency, node_count=len(mesh.faces))
    area = np.bincount(components, weights=mesh.area_faces)
    keep = area[components] >= area_fraction * mesh.area
    if not keep.any():
        raise ValueError("The component cutoff removes every face")
    result = mesh.copy()
    result.update_faces(keep)
    result.remove_unreferenced_vertices()
    return result, {"component_area_fraction": area_fraction, "removed_components": int((area < area_fraction * mesh.area).sum()),
                    "component_retained_area_fraction": float(result.area / mesh.area)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", type=Path, required=True)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--radius-factor", type=float, required=True)
    parser.add_argument("--min-component-area-fraction", type=float)
    parser.add_argument("--normal-weight", type=float, default=1)
    args = parser.parse_args()
    cloud = trimesh.load(args.cloud, process=False)
    mesh = trimesh.load(args.mesh, process=False)
    if not isinstance(cloud, trimesh.PointCloud) or not isinstance(mesh, trimesh.Trimesh):
        parser.error("Expected a fused point cloud and a triangle mesh")
    if args.normal_weight == 1:
        support = CloudSupport(np.asarray(cloud.vertices))
    else:
        from filter_colmap_fused_views import read_cloud_geometry

        points, normals = read_cloud_geometry(args.cloud)
        support = CloudSupport(points, normals, args.normal_weight)
    result, diagnostics = supported_mesh(mesh, support.face_ratios(mesh), args.radius_factor)
    if args.min_component_area_fraction is not None:
        result, component_stats = remove_small_components(result, args.min_component_area_fraction)
        diagnostics.update(component_stats)
        diagnostics["retained_faces"] = len(result.faces)
        diagnostics["retained_area_fraction"] = float(result.area / mesh.area)
    result.export(args.output, file_type="ply")
    print(json.dumps(diagnostics))


if __name__ == "__main__":
    main()
