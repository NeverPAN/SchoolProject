"""Score same-sweep PatchMatch rejections and individual rule relaxations on a fixed ETH3D scan."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from e7_holdout_depth import camera_rows, extrinsics, read_depth, read_poses
from evaluate_eth3d_stages import (
    add_visibility_input_args, load_fixed_visibility, read_json, stage_distances,
    summarize_distances, unproject_geometric_depth,
)
from evaluate_eth3d_visibility import basename
from evaluate_geometry import sha256_file


FAILURE_BITS = {"triangulation_angle": 1, "surface_incidence": 2,
                "photometric_probability": 4, "geometric_reprojection": 8}
SUPPORT_RULE = "minimum_support_two_to_one"


def read_failures(path: Path) -> np.ndarray:
    raw = path.read_bytes()
    width, height, views, body = raw.split(b"&", 3)
    return np.frombuffer(body, dtype=np.uint8).reshape(int(views), int(height), int(width))


def same_sweep_masks(before, after, failures):
    if before.shape != after.shape or failures.shape[1:] != before.shape or len(failures) < 2:
        raise ValueError("Mismatched dimensions or fewer than two source views")
    if (failures > 15).any():
        raise ValueError("Unknown reason bits")
    support = np.count_nonzero(failures == 0, axis=0)
    keep = support >= 2
    if not np.array_equal(after, np.where(keep, before, 0), equal_nan=True):
        raise ValueError("Recorded reasons do not reproduce the actual filtered depths")
    valid = np.isfinite(before) & (before > 0)
    rejected = valid & ~keep
    rescued = {rule: rejected & (np.count_nonzero((failures & (15 ^ bit)) == 0, axis=0) >= 2)
               for rule, bit in FAILURE_BITS.items()}
    rescued[SUPPORT_RULE] = rejected & (support == 1)
    return valid, valid & keep, rescued


def collect_points(work: Path, camera_dir: Path, images, alignment, prior):
    paths = {name: camera_dir / name for name in ("cameras.txt", "images.txt")}
    hashes = {name: sha256_file(path) for name, path in paths.items()}
    if hashes != prior["geometric"]["camera_files"]:
        raise ValueError(f"Dense cameras differ for {work.name}")
    cameras = camera_rows(paths["cameras.txt"])
    poses = {basename(name): item[0] for name, item in read_poses(paths["images.txt"]).items()}
    if set(poses) != set(images):
        raise ValueError(f"Dense image list differs for {work.name}")
    photo_hashes = {entry["image"]: entry["sha256"] for entry in prior["photometric"]["per_view"]}
    parts = {name: [] for name in ("before", "after", *FAILURE_BITS, SUPPORT_RULE)}
    per_view = []
    trace = work / "trace"
    folder = work / "dense/stereo/depth_maps"
    for image in images:
        pre_path = trace / f"{image}.pre.bin"
        post_path = folder / f"{image}.geometric.bin"
        reasons_path = trace / f"{image}.failures.bin"
        sources_path = trace / f"{image}.sources.txt"
        photo_path = folder / f"{image}.photometric.bin"
        if sha256_file(photo_path) != photo_hashes[image]:
            raise ValueError(f"Photometric initializations differ for {work.name}/{image}")
        before, after, failures = read_depth(pre_path), read_depth(post_path), read_failures(reasons_path)
        sources = sources_path.read_text(encoding="utf-8").splitlines()
        source_names = set(sources)
        if not (len(source_names) == len(sources) == len(failures) and source_names <= set(images) - {image}):
            raise ValueError(f"Source view identities differ for {work.name}/{image}")
        valid, keep, rescued = same_sweep_masks(before, after, failures)
        rotation, translation = extrinsics(poses[image])
        camera = cameras[poses[image].split(maxsplit=9)[8]]
        masks = {"before": valid, "after": keep, **rescued}
        for name, mask in masks.items():
            points = unproject_geometric_depth(np.where(mask, before, 0), camera, rotation, translation, alignment)
            parts[name].append(points)
        overlap = np.count_nonzero(np.sum(list(rescued.values()), axis=0) >= 2)
        per_view.append({"image": image, "width": before.shape[1], "height": before.shape[0],
                         "source_views": sources, "sample_counts": {k: int(v.sum()) for k, v in masks.items()},
                         "rejected_recoverable_by_multiple_relaxations": int(overlap),
                         "sha256": {"before": sha256_file(pre_path), "after": sha256_file(post_path),
                                     "failures": sha256_file(reasons_path), "sources": sha256_file(sources_path),
                                     "photometric": photo_hashes[image]}})
    return parts, {"camera_files": hashes, "per_view": per_view}


def audit_arm(edge, work, cameras, prior, images, alignment, score, thresholds):
    parts, metadata = collect_points(work, cameras, images, alignment, prior)

    def score_points(name):
        points = np.concatenate(parts.pop(name))
        count = len(points)
        values = score(points)
        print(f"Scored {edge} px {name}: {count:,} pixels", flush=True)
        return count, values

    before_count, pre = score_points("before")
    after_count, post = score_points("after")
    before = {"sample_count": before_count, **summarize_distances(*pre, thresholds)}
    after = {"sample_count": after_count, **summarize_distances(*post, thresholds)}
    if np.any(pre[1] > post[1]):
        raise ValueError("Filtering expanded coverage even though it only deleted samples")
    del pre
    rules = {}
    for rule in (*FAILURE_BITS, SUPPORT_RULE):
        rescue_count, (prediction, distances, excluded, unsupported) = score_points(rule)
        summary = summarize_distances(np.concatenate((post[0], prediction)), np.minimum(post[1], distances),
                                      post[2] + excluded, post[3] + unsupported, thresholds)
        rules[rule] = {"restored_prediction_samples": rescue_count,
                       "restored_visible_scan_points": [x["covered_count"] - y["covered_count"]
                                                        for x, y in zip(summary["thresholds"], after["thresholds"])],
                       "restored_sample_error": summarize_distances(prediction, distances, excluded, unsupported, thresholds),
                       "relaxed_score": summary}
    return {"long_edge_px": int(edge), "before": before, "after": after, "rules": rules, **metadata}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_visibility_input_args(parser)
    parser.add_argument("--patchmatch-evidence", type=Path, required=True)
    parser.add_argument("--camera-arm", type=Path, action="append", required=True,
                        help="Original dense-camera-txt directory, in the same order as --arm")
    args = parser.parse_args()
    if len(args.camera_arm) != len(args.arm):
        parser.error("Each arm requires one camera directory")
    prior = read_json(args.baseline)
    patchmatch = read_json(args.patchmatch_evidence)
    digest = sha256_file(args.baseline)
    if digest != patchmatch["prior_visibility_sha256"]:
        parser.error("The PatchMatch evidence used a different visibility baseline")
    thresholds = patchmatch["geometry_thresholds_m"]
    bound = np.nextafter(max(thresholds), np.inf)
    reference, groups, alignment = load_fixed_visibility(args, prior)
    tree, visible = cKDTree(reference), reference[groups == 2]
    by_edge = {str(arm["long_edge_px"]): arm for arm in patchmatch["arms"]}

    def score(points):
        return stage_distances(points, tree, visible, groups, bound)

    arms = [audit_arm(edge, work, cameras, by_edge[edge], prior["images"], alignment, score, thresholds)
            for (edge, work), cameras in zip(args.arm, args.camera_arm)]
    output = {"schema_version": 1, "visibility_sha256": digest,
              "prior_patchmatch_evidence_sha256": sha256_file(args.patchmatch_evidence),
              "reference": prior["reference"], "visible_reference_count": len(visible),
              "minimum_support": 2, "geometry_thresholds_m": thresholds, "failure_bits": FAILURE_BITS, "arms": arms}
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
