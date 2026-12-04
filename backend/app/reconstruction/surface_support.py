"""Point-cloud support and mesh coverage checks for Poisson candidates."""
from __future__ import annotations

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

    def face_ratios(self, mesh: trimesh.Trimesh, check_cancel=None) -> np.ndarray:
        return _face_maximum(mesh, self.ratios, check_cancel)


def _face_maximum(mesh: trimesh.Trimesh, measure, check_cancel=None) -> np.ndarray:
    """Evaluate each shared vertex and edge midpoint once, then take face maxima."""
    if check_cancel:
        check_cancel()
    vertices = measure(mesh.vertices)
    if check_cancel:
        check_cancel()
    edges = measure(mesh.vertices[mesh.edges_unique].mean(axis=1))
    if check_cancel:
        check_cancel()
    centers = measure(mesh.triangles_center)
    return np.maximum.reduce((vertices[mesh.faces].max(axis=1),
                              edges[mesh.faces_unique_edges].max(axis=1), centers))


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

# These thresholds are reconstruction evidence proxies, including on scenes with no reference scan.
CLOUD_COVERAGE_TARGET = .90


class SurfaceCoverage:
    def __init__(self, cloud: np.ndarray, point_index):
        rng = np.random.default_rng(0)
        self.probes = cloud[rng.choice(len(cloud), min(30000, len(cloud)), replace=False)]
        self.point_index = point_index.tree
        self.support_radius = point_index.radius
        self.coverage_radius = self.support_radius

    def metrics(self, mesh: trimesh.Trimesh) -> dict:
        if not np.isfinite(mesh.area) or mesh.area <= 0:
            raise ValueError("A coverage candidate must have positive finite surface area")
        samples, _ = trimesh.sample.sample_surface(mesh, 180000, seed=0)
        # Keep samples on broad triangles and vertices around the densely tessellated detail.
        cloud_distance = cKDTree(np.vstack((mesh.vertices, samples))).query(self.probes, workers=4)[0]
        distances = self.point_index.query(samples, workers=4)[0]
        unsupported = float((distances > self.support_radius).mean())
        return {"coverage": float((cloud_distance <= self.coverage_radius).mean()),
                "unsupported_area": float(unsupported * mesh.area),
                "unsupported_fraction": unsupported,
                "area": float(mesh.area),
                "coverage_radius": float(self.coverage_radius)}

    def restrict_to_support_radius(self, mesh: trimesh.Trimesh, check_cancel=None) -> trimesh.Trimesh:
        distances = _face_maximum(mesh, lambda samples: self.point_index.query(samples, workers=4)[0], check_cancel)
        restricted, _ = supported_mesh(mesh, distances, self.support_radius)
        return restricted


def prefer_supported_mesh(original: dict, candidate: dict) -> bool:
    original_supported = original["area"] - original["unsupported_area"]
    candidate_supported = candidate["area"] - candidate["unsupported_area"]
    added_area_budget = .60 * max(0., candidate_supported - original_supported)
    return (candidate["coverage"] >= original["coverage"] + .06
            and candidate["unsupported_fraction"] <= min(.28, original["unsupported_fraction"] + .12)
            and candidate["unsupported_area"] <= original["unsupported_area"] + added_area_budget)


def build_supported_mesh(raw: Path, target: Path, cloud: np.ndarray, normals: np.ndarray,
                         check_cancel=None) -> trimesh.Trimesh:
    support = CloudSupport(cloud, normals, normal_weight=3.)
    mesh = trimesh.load_mesh(raw, process=False)
    selected, _ = supported_mesh(mesh, support.face_ratios(mesh, check_cancel), radius_factor=2.65)
    selected.export(target, file_type="ply")
    return selected
