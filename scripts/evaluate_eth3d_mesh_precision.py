"""Measure fixed-cloud mesh variants and characterize unsupported surfaces on ETH3D."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
import trimesh

from evaluate_eth3d_stages import add_visibility_input_args, load_fixed_visibility, read_json, stage_scores
from evaluate_eth3d_visibility import visible_prediction_mask
from evaluate_geometry import load_samples, sha256_file
from point_supported_mesh import CloudSupport, supported_mesh


def mesh_diagnostics(samples, cloud_tree, reference_tree, groups, bound):
    nearest_scan, point_index = reference_tree.query(samples, workers=6, distance_upper_bound=bound)
    keep = visible_prediction_mask(groups, nearest_scan, point_index)
    nearest_fused = cloud_tree.query(samples[keep], workers=6)[0]
    nearest_scan = nearest_scan[keep]
    bands = []
    edges = (0.0, 0.01, 0.02, 0.05, float("inf"))
    for lo, hi in zip(edges, edges[1:]):
        in_band = (nearest_fused >= lo) & (nearest_fused < hi)
        bands.append({"cloud_distance_min_m": lo, "cloud_distance_max_m": hi if np.isfinite(hi) else None,
                      "samples": int(in_band.sum()), "within_2cm_of_scan": int((in_band & (nearest_scan <= 0.02)).sum())})
    return bands


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_visibility_input_args(parser)
    parser.add_argument("--paired-evidence", type=Path, required=True)
    parser.add_argument("--poisson-variant", action="append", required=True)
    parser.add_argument("--filter-base", action="append", required=True)
    parser.add_argument("--radius-factor", type=float, action="append", required=True)
    args = parser.parse_args()
    prior = read_json(args.baseline)
    previous = read_json(args.paired_evidence)
    digest = sha256_file(args.baseline)
    if previous["visibility_sha256"] != digest:
        parser.error("Previous pairs used a different visibility baseline")
    thresholds = previous["geometry_thresholds_m"]
    previous_arms = {str(a["edge"]): a["stages_per_support"] for a in previous["arms"]}
    bound = np.nextafter(max(thresholds), np.inf)
    reference, groups, alignment = load_fixed_visibility(args, prior)
    tree, visible = cKDTree(reference), reference[groups == 2]
    arms = []
    for name, work in args.arm:
        edge, support = name.split("-")
        paired = previous_arms[edge][support]
        cloud, meta = load_samples(work / "fused.ply", 1, 0)
        if paired["fusion"]["sha256"] != meta["sha256"]:
            raise ValueError(f"Unexpected fused input in {name}")
        cloud_support = CloudSupport(cloud)
        fitted_tree = cKDTree(cloud @ alignment[:3, :3].T + alignment[:3, 3])

        def score(path):
            print(f"Scoring {name} {path.name}", flush=True)
            samples, geometry = load_samples(path, prior["mesh_samples"], prior["seed"] + 1, transform=alignment)
            result, _ = stage_scores(samples, tree, visible, groups, thresholds, bound)
            bands = mesh_diagnostics(samples, fitted_tree, tree, groups, bound)
            return {**geometry, **result, "mesh_sample_distance_to_fused_points": bands}

        fixed = score(work / "baseline.ply")
        if (fixed["sha256"] != paired["poisson"]["sha256"]
                or fixed["thresholds"] != paired["poisson"]["thresholds"]):
            raise ValueError(f"Fixed baseline does not reproduce the previous mesh in {name}")
        results = {"baseline": fixed}
        for tag in args.poisson_variant:
            results[tag] = score(work / f"{tag}.ply")
        for tag in args.filter_base:
            mesh = trimesh.load(work / f"{tag}.ply", process=False)
            face_ratios = cloud_support.face_ratios(mesh.triangles)
            for factor in args.radius_factor:
                label = f"{tag}-support-{factor:g}"
                path = work / f"{label}.ply"
                candidate, diagnostics = supported_mesh(mesh, face_ratios, factor)
                candidate.export(path, file_type="ply")
                results[label] = {**score(path), **diagnostics}
        arms.append({"label": name, "fused_sha256": meta["sha256"], "variants": results})
        report = {"schema_version": 1, "visibility_sha256": digest, "visible_reference_count": len(visible),
                  "geometry_thresholds_m": thresholds, "poisson_variants": args.poisson_variant,
                  "filter_bases": args.filter_base, "radius_factors": args.radius_factor, "arms": arms}
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
