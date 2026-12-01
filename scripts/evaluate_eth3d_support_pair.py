"""Compare the effects of a PatchMatch support gate through fusion and meshing."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from evaluate_eth3d_stages import (
    add_visibility_input_args, depth_points, load_fixed_visibility, read_json, stage_scores,
)
from evaluate_geometry import load_samples, sha256_file


STAGES = ("patchmatch_depth", "fusion", "poisson")


def paired_hits(baseline, relaxed, thresholds):
    if np.any(baseline["patchmatch_depth"] & ~relaxed["patchmatch_depth"]):
        raise ValueError("Adding valid depths removed an existing depth hit")

    def count(mask):
        return int(np.count_nonzero(mask))

    rows = []
    for i, threshold in enumerate(thresholds):
        added_at_depth = relaxed["patchmatch_depth"][i] & ~baseline["patchmatch_depth"][i]
        stages = {}
        for stage in STAGES:
            before, after = baseline[stage][i], relaxed[stage][i]
            stages[stage] = {"new_hits": count(after & ~before), "lost_hits": count(before & ~after),
                             "new_depth_hits_reached": count(added_at_depth & after),
                             "new_depth_hits_also_new_here": count(added_at_depth & after & ~before)}
        rows.append({"threshold_m": threshold, **stages})
    return rows


def audit_pair(edge, work, prior, camera_hashes, alignment, score, thresholds):
    run = read_json(work / "run.json")
    if str(run["edge"]) != edge:
        raise ValueError(f"Unexpected resolution for {work}")
    images = prior["images"]
    if set(view["image"] for view in run["pairs"]) != set(images):
        raise ValueError(f"Capture views differ for {work.name}")
    arms, all_hits = {}, {}
    pairs = {view["image"]: view for view in run["pairs"]}
    for support in (2, 1):
        arm = work / f"support-{support}"
        points, meta = depth_points(arm, images, alignment)
        if meta["camera_files"] != camera_hashes:
            raise ValueError(f"Dense cameras differ for {arm}")
        for view in meta["per_view"]:
            pair = pairs[view["image"]]
            valid = pair["support_2"] + (pair["added_with_support_1"] if support == 1 else 0)
            if view["valid_depth_pixels"] != valid:
                raise ValueError(f"Captured pixel counts differ for {arm}/{view['image']}")
            if support == 2 and view["sha256"] != pair["capture_sha256"]["post_depth"]:
                raise ValueError(f"Baseline depth changed for {arm}/{view['image']}")
        result, hits = score(points)
        del points
        arm_results = {"patchmatch_depth": {**result, **meta}}
        arm_hits = {"patchmatch_depth": hits}
        print(f"Scored {run['edge']} px, support {support}, depth", flush=True)
        for stage, filename in (("fusion", "fused.ply"), ("poisson", "mesh.ply")):
            points, meta = load_samples(arm / filename, prior["mesh_samples"], prior["seed"] + 1, transform=alignment)
            result, hits = score(points)
            arm_results[stage] = {**result, **meta}
            arm_hits[stage] = hits
            print(f"Scored {run['edge']} px, support {support}, {stage}", flush=True)
        arms[str(support)], all_hits[support] = arm_results, arm_hits
    return {**run, "stages_per_support": arms, "visible_hit_changes": paired_hits(all_hits[2], all_hits[1], thresholds)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_visibility_input_args(parser)
    parser.add_argument("--patchmatch-evidence", required=True, type=Path)
    args = parser.parse_args()
    prior = read_json(args.baseline)
    visibility, = prior["visibility_results"]
    thresholds = [row["threshold_m"] for row in visibility["predictions"][0]["visible_region_scores"]["thresholds"]]
    bound = np.nextafter(max(thresholds), np.inf)
    reference, groups, alignment = load_fixed_visibility(args, prior)
    tree, visible = cKDTree(reference), reference[groups == 2]

    def score(points):
        return stage_scores(points, tree, visible, groups, thresholds, bound)

    captured = read_json(args.patchmatch_evidence)
    if captured["prior_visibility_sha256"] != sha256_file(args.baseline):
        parser.error("The previous dense cameras were scored with a different visibility baseline")
    cameras = {str(arm["long_edge_px"]): arm["geometric"]["camera_files"] for arm in captured["arms"]}
    arms = [audit_pair(edge, work, prior, cameras[edge], alignment, score, thresholds) for edge, work in args.arm]
    report = {"schema_version": 1, "visibility_sha256": sha256_file(args.baseline),
              "patchmatch_evidence_sha256": sha256_file(args.patchmatch_evidence),
              "reference": prior["reference"], "visible_reference_count": len(visible),
              "geometry_thresholds_m": thresholds, "arms": arms}
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
