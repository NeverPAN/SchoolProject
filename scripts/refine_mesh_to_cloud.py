"""Move supported mesh vertices toward locally agreeing fused tangent planes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
import trimesh

from filter_colmap_fused_views import read_cloud_geometry


def project_to_planes(vertices, vertex_normals, cloud, normals, max_step):
    if not np.isfinite(max_step) or max_step <= 0 or len(cloud) < 8:
        raise ValueError("Expected a positive movement limit and at least eight cloud points")
    if not all(np.isfinite(x).all() for x in (vertices, vertex_normals, cloud, normals)):
        raise ValueError("Mesh and cloud data must be finite")
    tree = cKDTree(cloud)
    distances, ids = tree.query(vertices, k=8, workers=6)
    anchors = normals[ids[:, 0]].copy()
    norms = np.linalg.norm(anchors, axis=1)
    anchors /= np.where(norms > 0, norms, 1)[:, None]
    spacing = distances[:, -1]
    offsets = np.einsum("ijk,ik->ij", cloud[ids] - vertices[:, None, :], anchors)
    agreement = np.einsum("ijk,ik->ij", normals[ids], anchors) >= 0.85
    agreement &= np.abs(offsets - offsets[:, :1]) <= 0.5 * spacing[:, None]
    eligible = ((agreement.sum(axis=1) >= 4) & (norms > 0) & (spacing > 0)
                & (np.abs(np.sum(vertex_normals * anchors, axis=1)) >= 0.85))
    # Require the neighborhood to agree on a local patch before moving its vertex.
    offsets = np.where(agreement[eligible], offsets[eligible], np.nan)
    displacement = np.zeros(len(vertices), dtype=float)
    displacement[eligible] = np.clip(np.nanmedian(offsets, axis=1), -max_step * spacing[eligible],
                                     max_step * spacing[eligible])
    return vertices + displacement[:, None] * anchors, displacement


def refine_mesh(mesh, cloud_path, max_step):
    cloud, normals = read_cloud_geometry(cloud_path)
    lengths = np.linalg.norm(normals, axis=1)
    normals = normals / np.where(lengths > 0, lengths, 1)[:, None]
    output = mesh.copy()
    output.vertices, movement = project_to_planes(np.asarray(mesh.vertices), np.asarray(mesh.vertex_normals),
                                                  cloud, normals, max_step)
    return output, {"max_step": max_step, "moved_vertices": int(np.count_nonzero(movement)),
                    "vertex_count": len(movement), "largest_displacement_model_units": float(np.abs(movement).max())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", type=Path, required=True)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-step", type=float, required=True)
    args = parser.parse_args()
    mesh = trimesh.load(args.mesh, process=False)
    if not isinstance(mesh, trimesh.Trimesh) or not len(mesh.faces):
        parser.error("Expected a nonempty triangle mesh")
    output, info = refine_mesh(mesh, args.cloud, args.max_step)
    output.export(args.output, file_type="ply")
    print(json.dumps(info))


if __name__ == "__main__":
    main()
