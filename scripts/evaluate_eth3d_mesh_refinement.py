"""Compare inexpensive fixed-cloud mesh refinements on the fixed ETH3D Pipes visible scan."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
import trimesh

from evaluate_eth3d_stages import add_visibility_input_args, load_fixed_visibility, read_json, stage_scores
from evaluate_geometry import load_samples, sha256_file
from filter_colmap_fused_views import read_cloud_geometry
from point_supported_mesh import CloudSupport, remove_small_components, supported_mesh
from refine_mesh_to_cloud import refine_mesh


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_visibility_input_args(parser)
    parser.add_argument("--previous", type=Path, required=True, help="Previous mesh precision evidence")
    parser.add_argument("--mesh-root", type=Path, required=True, help="Previous mesh precision work directory")
    parser.add_argument("--variant", action="append", default=[])
    parser.add_argument("--plane-step", type=float, action="append", default=[])
    parser.add_argument("--directional", action="store_true")
    parser.add_argument("--directional-base", action="append", default=[])
    args = parser.parse_args()
    if not (args.variant or args.plane_step or args.directional or args.directional_base):
        parser.error("Specify at least one refinement")
    visibility = read_json(args.baseline)
    previous = read_json(args.previous)
    digest = sha256_file(args.baseline)
    if previous["visibility_sha256"] != digest:
        parser.error("The previous experiment used a different visibility baseline")
    old_scores = {arm["label"]: arm for arm in previous["arms"]}
    thresholds = previous["geometry_thresholds_m"]
    bound = np.nextafter(max(thresholds), np.inf)
    reference, groups, alignment = load_fixed_visibility(args, visibility)
    tree, visible = cKDTree(reference), reference[groups == 2]

    def evaluate(path):
        samples, meta = load_samples(path, visibility["mesh_samples"], visibility["seed"] + 1, transform=alignment)
        scores, _ = stage_scores(samples, tree, visible, groups, thresholds, bound)
        print(f"{path.parent.name} {path.name}: {scores['thresholds'][0]['f_score']:.4f}", flush=True)
        return {**meta, **scores}

    arms = []
    for edge, work in args.arm:
        source = args.mesh_root / f"{edge}-1"
        prior = old_scores[f"{edge}-1"]
        cloud = source / "fused.ply"
        if sha256_file(cloud) != prior["fused_sha256"]:
            raise ValueError(f"The original point cloud has changed for {edge}")
        baseline_path = source / "d11-t10-w1-support-1.75.ply"
        baseline = evaluate(baseline_path)
        old = prior["variants"]["d11-t10-w1-support-1.75"]
        if baseline["sha256"] != old["sha256"] or baseline["thresholds"] != old["thresholds"]:
            raise ValueError(f"Baseline comparison failed for {edge}")

        reference_mesh = trimesh.load(baseline_path, process=False)
        rows = {"baseline": baseline}
        for cutoff in (0.0005, 0.002) if args.variant else ():
            name = f"baseline-area-{cutoff:g}"
            candidate, stats = remove_small_components(reference_mesh, cutoff)
            path = work / f"{name}.ply"
            candidate.export(path, file_type="ply")
            rows[name] = {**evaluate(path), **stats}

        for step in args.plane_step:
            name = f"baseline-plane-{step:g}"
            candidate, stats = refine_mesh(reference_mesh, cloud, step)
            path = work / f"{name}.ply"
            candidate.export(path, file_type="ply")
            rows[name] = {**evaluate(path), **stats}

        if args.directional or args.directional_base:
            surfaces = {name: work / f"{name}.ply" for name in args.directional_base}
            if args.directional:
                surfaces[""] = source / "d11-t10-w1.ply"
            for weight, radii in ((2, (2.0, 2.35)), (3, (2.15, 2.5, 2.65, 2.75))):
                support = CloudSupport(*read_cloud_geometry(cloud), normal_weight=weight)
                for label, mesh_path in surfaces.items():
                    mesh = trimesh.load(mesh_path, process=False)
                    if not isinstance(mesh, trimesh.Trimesh) or not len(mesh.faces) or not np.isfinite(mesh.vertices).all():
                        rows[label] = {"rejected": "Directional support requires a finite triangle mesh",
                                       "input_mesh_sha256": sha256_file(mesh_path)}
                        continue
                    ratios = support.face_ratios(mesh)
                    for radius in radii:
                        prefix = f"{label}-" if label else ""
                        name = f"{prefix}normal-weight-{weight:g}-radius-{radius:g}"
                        candidate, stats = supported_mesh(mesh, ratios, radius)
                        path = work / f"{name}.ply"
                        candidate.export(path, file_type="ply")
                        rows[name] = {**evaluate(path), **stats, "normal_weight": weight}

        supports = {}
        for name in args.variant:
            vis_minimum = name.split("-")[0]
            if vis_minimum not in supports:
                points = cloud if vis_minimum == "views0" else work / f"{vis_minimum}.ply"
                vertices, meta = load_samples(points, 1, 0)
                supports[vis_minimum] = (CloudSupport(vertices), meta)
            support, meta = supports[vis_minimum]
            mesh = trimesh.load(work / f"{name}.ply", process=False)
            if not isinstance(mesh, trimesh.Trimesh) or not len(mesh.faces) or not np.isfinite(mesh.vertices).all():
                rows[name] = {"rejected": "Poisson output has no faces or contains nonfinite vertices",
                              "input_mesh_sha256": sha256_file(work / f"{name}.ply")}
                print(f"{edge} {name}: {rows[name]['rejected']}", flush=True)
                continue
            candidate, stats = supported_mesh(mesh, support.face_ratios(mesh), 1.75)
            path = work / f"{name}-supported.ply"
            candidate.export(path, file_type="ply")
            rows[name] = {**evaluate(path), **stats, "cloud_sha256": meta["sha256"], "cloud_points": meta["input_points"]}

        arms.append({"long_edge_px": int(edge), "fused_sha256": prior["fused_sha256"], "variants": rows})
        report = {"visibility_sha256": digest, "previous_sha256": sha256_file(args.previous),
                  "visible_reference_count": len(visible), "geometry_thresholds_m": thresholds, "arms": arms}
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
