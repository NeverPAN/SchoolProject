"""Build an experimental Poisson mesh candidate using only fused-point support."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.reconstruction.surface_support import CloudSupport, supported_mesh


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
