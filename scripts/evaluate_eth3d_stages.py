"""Audit coverage through existing geometric depths, fusion and mesh in a fixed ETH3D region."""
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


def geometric_depth_points(work: Path, images: list[str], alignment: np.ndarray) -> tuple[np.ndarray, dict]:
    model_dir = work / "dense-camera-txt"
    poses = read_poses(model_dir / "images.txt")
    cameras = camera_rows(model_dir / "cameras.txt")
    camera_by_name = {basename(name): row for name, (row, _) in poses.items()}
    if len(camera_by_name) != len(poses) or set(camera_by_name) != set(images):
        raise ValueError(f"Dense camera image names differ from the original run: {work.name}")
    parts, views = [], []
    for name in images:
        path = work / "dense/stereo/depth_maps" / f"{name}.geometric.bin"
        depth = read_depth(path)
        row = camera_by_name[name]
        rotation, translation = extrinsics(row)
        points = unproject_geometric_depth(depth, cameras[row.split(maxsplit=9)[8]], rotation, translation, alignment)
        parts.append(points)
        views.append({"image": name, "width": depth.shape[1], "height": depth.shape[0],
                      "total_pixels": int(depth.size), "valid_depth_pixels": len(points), "sha256": sha256_file(path)})
    if not any(len(points) for points in parts):
        raise ValueError(f"No valid geometric depths: {work.name}")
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


def stage_scores(points, reference_tree, visible_reference, groups, thresholds, bound):
    nearest, index = reference_tree.query(points, workers=6, distance_upper_bound=bound)
    keep = visible_prediction_mask(groups, nearest, index)
    prediction_distances = nearest[keep]
    distances = cKDTree(points[keep]).query(visible_reference, workers=6, distance_upper_bound=bound)[0]
    limit = max(thresholds)
    result = {"reference_count": len(visible_reference), "prediction_count": len(prediction_distances),
              "excluded_near_unconfirmed_reference_count": int((~keep).sum()),
              "unsupported_prediction_count_kept": int((~np.isfinite(nearest)).sum()),
              "thresholds": quality_rows(prediction_distances, distances, thresholds),
              "prediction_to_scan_error": distance_errors(prediction_distances, limit),
              "scan_to_prediction_error": distance_errors(distances, limit)}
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


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--scan-pose", required=True, type=Path)
    parser.add_argument("--input-cameras", required=True, type=Path)
    parser.add_argument("--depth-cameras", required=True, type=Path)
    parser.add_argument("--depth-dir", required=True, type=Path)
    parser.add_argument("--alignment", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path, help="Existing paired visibility score JSON")
    parser.add_argument("--arm", required=True, type=prediction_argument, action="append", metavar="EDGE=PATH")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    prior = read_json(args.baseline)
    prior_pass, = prior["visibility_results"]
    prior_scores = {record["label"]: record for record in prior_pass["predictions"]}
    images, samples, seed = prior["images"], prior["mesh_samples"], prior["seed"]
    tolerance = prior_pass["depth_tolerance_m"]
    thresholds = [row["threshold_m"] for row in next(iter(prior_scores.values()))["visible_region_scores"]["thresholds"]]
    bound = np.nextafter(max(thresholds), np.inf)
    scan_to_world = load_scan_pose(args.scan_pose, args.reference.name)
    if sha256_file(args.scan_pose) != prior["scan_pose_sha256"] or sha256_file(args.alignment) != prior["prediction_alignment_sha256"]:
        parser.error("Scan pose and prediction alignment must match the earlier visibility audit")
    alignment = np.asarray(read_json(args.alignment), dtype=float)
    check_similarity(alignment)
    for kind, folder in (("input", args.input_cameras), ("depth", args.depth_cameras)):
        if {name: sha256_file(folder / name) for name in ("cameras.txt", "images.txt")} != prior["camera_files"][kind]:
            parser.error(f"{kind} cameras differ from the earlier visibility audit")
    reference, info = load_samples(args.reference, samples, seed)
    if info != prior["reference"]:
        parser.error("Reference scan must match the earlier visibility audit")
    classes, views = count_views(reference, images, load_views(args.input_cameras, scan_to_world),
                                 load_views(args.depth_cameras, scan_to_world), args.depth_dir, [tolerance])
    groups, = classes
    if group_records(groups) != prior_pass["scan_groups"] or views != prior["views"]:
        parser.error("Visible groups or individual depth files differ from the earlier visibility audit")
    visible_reference = reference[groups == 2]
    reference_tree = cKDTree(reference)

    results = []
    for edge, work in args.arm:
        print(f"Starting {edge} px stage audit", flush=True)
        points, meta = geometric_depth_points(work, images, alignment)
        depth, depth_hits = stage_scores(points, reference_tree, visible_reference, groups, thresholds, bound)
        del points
        depth.update(meta)
        print(f"Scored {edge} px geometric depths", flush=True)
        clouds = []
        hits = []
        for label, filename in (("fused", "fused.ply"), ("poisson", "mesh.ply")):
            points, meta = load_samples(work / filename, samples, seed + 1, transform=alignment)
            result, covered = stage_scores(points, reference_tree, visible_reference, groups, thresholds, bound)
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
    report = {"schema_version": 1, "prior_visibility_sha256": sha256_file(args.baseline), "reference": info,
              "visible_reference_count": len(visible_reference), "visibility_depth_tolerance_m": tolerance,
              "reference_frame": "ETH3D scan native coordinates", "geometry_thresholds_m": thresholds,
              "distance_summary_limit_m": max(thresholds), "mesh_samples": samples, "seed": seed, "images": images,
              "arms": results}
    args.output.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
