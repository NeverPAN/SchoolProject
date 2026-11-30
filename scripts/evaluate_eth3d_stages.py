"""Audit coverage through existing PatchMatch depths, fusion and mesh in a fixed ETH3D region."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from e7_holdout_depth import camera_rows, extrinsics, read_depth, read_poses
from evaluate_eth3d_visibility import (basename, count_views, group_records, load_scan_pose, load_views,
                                       quality_rows, visible_prediction_mask)
from evaluate_geometry import check_similarity, load_samples, prediction_argument, sha256_file


def unproject_geometric_depth(depth, camera, rotation, translation, alignment):
    """COLMAP MVS 3.13 fusion coordinates, followed by the frozen model-to-scan transform."""
    width, height, fx, fy, cx, cy = camera
    scale_x, scale_y = depth.shape[1] / width, depth.shape[0] / height
    rows, columns = np.nonzero(np.isfinite(depth) & (depth > 0))
    z = depth[rows, columns].astype(np.float64)
    camera_points = np.column_stack((((columns / scale_x - cx) / fx) * z,
                                     ((rows / scale_y - cy) / fy) * z, z))
    camera_to_scan = alignment[:3, :3] @ rotation.T
    offset = alignment[:3, 3] - camera_to_scan @ translation
    return camera_points @ camera_to_scan.T + offset


def compare_depth_masks(photometric: np.ndarray, geometric: np.ndarray) -> tuple[np.ndarray, dict]:
    if photometric.shape != geometric.shape:
        raise ValueError("Paired photometric and geometric maps must have the same shape")
    photo_valid = np.isfinite(photometric) & (photometric > 0)
    geom_valid = np.isfinite(geometric) & (geometric > 0)
    common = photo_valid & geom_valid
    return np.where(common, photometric, 0), {
        "common_valid_pixels": int(common.sum()),
        "photometric_only_pixels": int((photo_valid & ~geom_valid).sum()),
        "geometric_only_pixels": int((geom_valid & ~photo_valid).sum()),
    }


def depth_points(work: Path, images: list[str], alignment: np.ndarray, kind: str = "geometric") -> tuple[np.ndarray, dict]:
    model_dir = work / "dense-camera-txt"
    poses = read_poses(model_dir / "images.txt")
    cameras = camera_rows(model_dir / "cameras.txt")
    camera_by_name = {basename(name): row for name, (row, _) in poses.items()}
    if len(camera_by_name) != len(poses) or set(camera_by_name) != set(images):
        raise ValueError(f"Dense camera image names differ from the original run: {work.name}")
    folder = work / "dense/stereo/depth_maps"
    map_kind = "photometric" if kind == "masked_photometric" else kind
    parts, views = [], []
    for name in images:
        path = folder / f"{name}.{map_kind}.bin"
        depth = read_depth(path)
        mask_details = {}
        if kind == "masked_photometric":
            depth, mask_details = compare_depth_masks(depth, read_depth(folder / f"{name}.geometric.bin"))
        row = camera_by_name[name]
        rotation, translation = extrinsics(row)
        points = unproject_geometric_depth(depth, cameras[row.split(maxsplit=9)[8]], rotation, translation, alignment)
        parts.append(points)
        views.append({"image": name, "width": depth.shape[1], "height": depth.shape[0],
                      "total_pixels": int(depth.size), "valid_depth_pixels": len(points), "sha256": sha256_file(path),
                      **mask_details})
    if not any(len(points) for points in parts):
        raise ValueError(f"No valid {kind} depths: {work.name}")
    union = np.concatenate(parts)
    return union, {"sample_count": len(union), "total_depth_pixels": sum(view["total_pixels"] for view in views),
                   "per_view": views, "camera_files": {name: sha256_file(model_dir / name)
                                                         for name in ("cameras.txt", "images.txt")}}


def distance_errors(distances: np.ndarray, limit: float) -> dict:
    close = distances[distances <= limit]
    return {"within_limit_count": len(close), "outside_limit_count": len(distances) - len(close),
            "median_within_limit_m": float(np.median(close)) if len(close) else None,
            "p95_within_limit_m": float(np.percentile(close, 95)) if len(close) else None,
            "mean_capped_at_limit_m": float(np.minimum(distances, limit).mean()) if len(distances) else None}


def stage_distances(points, reference_tree, visible_reference, groups, bound):
    nearest, index = reference_tree.query(points, workers=6, distance_upper_bound=bound)
    keep = visible_prediction_mask(groups, nearest, index)
    prediction_distances = nearest[keep]
    excluded = int((~keep).sum())
    unsupported = int((~np.isfinite(nearest)).sum())
    del nearest, index
    distances = cKDTree(points[keep]).query(visible_reference, workers=6, distance_upper_bound=bound)[0]
    return prediction_distances, distances, excluded, unsupported


def summarize_distances(prediction_distances, distances, excluded, unsupported, thresholds):
    limit = max(thresholds)
    return {"reference_count": len(distances), "prediction_count": len(prediction_distances),
              "excluded_near_unconfirmed_reference_count": excluded,
              "unsupported_prediction_count_kept": unsupported,
              "thresholds": quality_rows(prediction_distances, distances, thresholds),
              "prediction_to_scan_error": distance_errors(prediction_distances, limit),
              "scan_to_prediction_error": distance_errors(distances, limit)}


def stage_scores(points, reference_tree, visible_reference, groups, thresholds, bound):
    prediction, distances, excluded, unsupported = stage_distances(points, reference_tree, visible_reference, groups, bound)
    result = summarize_distances(prediction, distances, excluded, unsupported, thresholds)
    return result, np.less_equal(distances[None, :], np.asarray(thresholds)[:, None])


def transitions(depth_hits, fusion_hits, mesh_hits, thresholds):
    rows = []
    count = lambda mask: int(np.count_nonzero(mask))
    for threshold, depth, fusion, mesh in zip(thresholds, depth_hits, fusion_hits, mesh_hits):
        rows.append({"threshold_m": threshold,
                     "depth_to_fusion": {"lost": count(depth & ~fusion), "gained": count(~depth & fusion)},
                     "fusion_to_mesh": {"lost": count(fusion & ~mesh), "gained": count(~fusion & mesh)},
                     "mesh_missed": {"total": count(~mesh), "uncovered_by_every_stage": count(~depth & ~fusion & ~mesh),
                                     "covered_in_depth_only": count(depth & ~fusion & ~mesh),
                                     "covered_in_fusion": count(fusion & ~mesh)}})
    return rows


def patchmatch_transitions(photo_hits, masked_hits, geom_hits, thresholds):
    rows = []
    for threshold, photo, masked, geom in zip(thresholds, photo_hits, masked_hits, geom_hits):
        if np.any(masked & ~photo):
            raise ValueError("Masking photometric depths produced a new scan hit")
        photo_only = photo & ~geom
        rows.append({
            "threshold_m": threshold,
            "initial_missed": int((~photo).sum()),
            "photometric_to_geometric": {"lost": int(photo_only.sum()), "gained": int((~photo & geom).sum())},
            "mask_on_photometric": {"lost": int((photo & ~masked).sum())},
            "masked_photometric_to_geometric": {"lost": int((masked & ~geom).sum()),
                                                "gained": int((~masked & geom).sum())},
            "geometric_missed": {"total": int((~geom).sum()), "uncovered_in_both": int((~photo & ~geom).sum()),
                                 "photometric_hit_lost_by_mask": int((photo_only & ~masked).sum()),
                                 "photometric_hit_survived_mask": int((photo_only & masked).sum())},
        })
    return rows


def audit_patchmatch(edge, work, images, alignment, score, thresholds, prior_geometric):
    scores, hits = {}, {}
    for kind in ("photometric", "masked_photometric", "geometric"):
        points, meta = depth_points(work, images, alignment, kind)
        result, covered = score(points)
        del points
        scores[kind] = {**result, **meta}
        hits[kind] = covered
        print(f"Scored {edge} px {kind} depths", flush=True)
    if scores["geometric"] != prior_geometric:
        raise ValueError(f"Geometric depth files, camera model or scores changed at {edge} px")
    mask_views = scores["masked_photometric"]["per_view"]
    pixel_counts = {key: sum(view[key] for view in mask_views) for key in
                    ("common_valid_pixels", "photometric_only_pixels", "geometric_only_pixels")}
    return {"long_edge_px": int(edge), **scores, "pixel_counts": pixel_counts,
            "coverage_transitions": patchmatch_transitions(hits["photometric"], hits["masked_photometric"],
                                                            hits["geometric"], thresholds)}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def add_visibility_input_args(parser):
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--scan-pose", required=True, type=Path)
    parser.add_argument("--input-cameras", required=True, type=Path)
    parser.add_argument("--depth-cameras", required=True, type=Path)
    parser.add_argument("--depth-dir", required=True, type=Path)
    parser.add_argument("--alignment", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path, help="Existing paired visibility score JSON")
    parser.add_argument("--arm", required=True, type=prediction_argument, action="append", metavar="EDGE=PATH")
    parser.add_argument("--output", required=True, type=Path)


def load_fixed_visibility(args, prior):
    prior_pass, = prior["visibility_results"]
    tolerance = prior_pass["depth_tolerance_m"]
    scan_to_world = load_scan_pose(args.scan_pose, args.reference.name)
    if sha256_file(args.scan_pose) != prior["scan_pose_sha256"] or sha256_file(args.alignment) != prior["prediction_alignment_sha256"]:
        raise ValueError("Scan pose and prediction alignment must match the earlier visibility audit")
    alignment = np.asarray(read_json(args.alignment), dtype=float)
    check_similarity(alignment)
    for kind, folder in (("input", args.input_cameras), ("depth", args.depth_cameras)):
        if {name: sha256_file(folder / name) for name in ("cameras.txt", "images.txt")} != prior["camera_files"][kind]:
            raise ValueError(f"{kind} cameras differ from the earlier visibility audit")
    reference, info = load_samples(args.reference, prior["mesh_samples"], prior["seed"])
    if info != prior["reference"]:
        raise ValueError("Reference scan must match the earlier visibility audit")
    classes, views = count_views(reference, prior["images"], load_views(args.input_cameras, scan_to_world),
                                 load_views(args.depth_cameras, scan_to_world), args.depth_dir, [tolerance])
    groups, = classes
    if group_records(groups) != prior_pass["scan_groups"] or views != prior["views"]:
        raise ValueError("Visible groups or individual depth files differ from the earlier visibility audit")
    return reference, groups, alignment


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_visibility_input_args(parser)
    parser.add_argument("--patchmatch-baseline", type=Path,
                        help="Compare both kinds of depth maps and validate geometric depth scores against this stage audit")
    args = parser.parse_args()

    prior = read_json(args.baseline)
    prior_pass, = prior["visibility_results"]
    prior_scores = {record["label"]: record for record in prior_pass["predictions"]}
    images, samples, seed = prior["images"], prior["mesh_samples"], prior["seed"]
    tolerance = prior_pass["depth_tolerance_m"]
    thresholds = [row["threshold_m"] for row in next(iter(prior_scores.values()))["visible_region_scores"]["thresholds"]]
    bound = np.nextafter(max(thresholds), np.inf)
    try:
        reference, groups, alignment = load_fixed_visibility(args, prior)
    except ValueError as exc:
        parser.error(str(exc))
    visible_reference = reference[groups == 2]
    reference_tree = cKDTree(reference)
    patchmatch_prior = None
    visibility_digest = sha256_file(args.baseline)
    if args.patchmatch_baseline:
        patchmatch_prior = read_json(args.patchmatch_baseline)
        if patchmatch_prior["prior_visibility_sha256"] != visibility_digest:
            parser.error("PatchMatch baseline used a different visibility audit")
        prior_depths = {str(arm["long_edge_px"]): arm["patchmatch_depth"] for arm in patchmatch_prior["arms"]}

    def score(points):
        return stage_scores(points, reference_tree, visible_reference, groups, thresholds, bound)

    results = []
    for edge, work in args.arm:
        print(f"Starting {edge} px stage audit", flush=True)
        if patchmatch_prior is not None:
            results.append(audit_patchmatch(edge, work, images, alignment, score, thresholds, prior_depths[edge]))
            continue
        points, meta = depth_points(work, images, alignment)
        depth, depth_hits = score(points)
        del points
        depth.update(meta)
        print(f"Scored {edge} px geometric depths", flush=True)
        clouds = []
        hits = []
        for label, filename in (("fused", "fused.ply"), ("poisson", "mesh.ply")):
            points, meta = load_samples(work / filename, samples, seed + 1, transform=alignment)
            result, covered = score(points)
            earlier = prior_scores[f"{label}{edge}"]
            if earlier["sha256"] != meta["sha256"] or result["thresholds"] != earlier["visible_region_scores"]["thresholds"]:
                raise ValueError(f"Earlier visible-region counts differ: {edge} px {filename}")
            clouds.append({**result, **meta})
            hits.append(covered)
            print(f"Scored {edge} px {label}", flush=True)
        fusion, mesh = clouds
        fusion_hits, mesh_hits = hits
        results.append({"long_edge_px": int(edge), "patchmatch_depth": depth, "fused": fusion, "poisson": mesh,
                        "coverage_transitions": transitions(depth_hits, fusion_hits, mesh_hits, thresholds)})
    report = {"schema_version": 1, "prior_visibility_sha256": visibility_digest, "reference": prior["reference"],
              "visible_reference_count": len(visible_reference), "visibility_depth_tolerance_m": tolerance,
              "reference_frame": "ETH3D scan native coordinates", "geometry_thresholds_m": thresholds,
              "distance_summary_limit_m": max(thresholds), "mesh_samples": samples, "seed": seed, "images": images,
              "arms": results}
    if args.patchmatch_baseline:
        report["prior_stage_audit_sha256"] = sha256_file(args.patchmatch_baseline)
    args.output.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
