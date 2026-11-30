"""Audit which evaluated ETH3D scan points the supplied reconstruction photos can see."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from scipy.spatial import cKDTree

from e7_holdout_depth import extrinsics, read_poses
from evaluate_geometry import check_similarity, load_samples, prediction_argument, sha256_file

GROUPS = ("outside_all_input_frames", "visible_one_view", "visible_multiple_views",
          "foreground_in_all_input_frames", "undetermined")
BATCH_SIZE = 400_000


def basename(name: str) -> str:
    return name.replace("\\", "/").rsplit("/", 1)[-1]


def load_views(folder: Path, scan_to_world: np.ndarray) -> dict:
    cameras = {}
    for line in (folder / "cameras.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            camera_id, model, width, height, *parameters = line.split()
            parameter_count = {"PINHOLE": 4, "THIN_PRISM_FISHEYE": 12}.get(model)
            if len(parameters) != parameter_count:
                raise ValueError(f"Unsupported camera model or parameter count: {model}")
            cameras[camera_id] = (model, int(width), int(height), tuple(map(float, parameters)))
    views = {}
    for filename, (pose, _) in read_poses(folder / "images.txt").items():
        rotation, translation = extrinsics(pose)
        name = basename(filename)
        if name in views:
            raise ValueError(f"Duplicate camera image basename: {name}")
        views[name] = (rotation @ scan_to_world[:3, :3], rotation @ scan_to_world[:3, 3] + translation,
                       cameras[pose.split(maxsplit=9)[8]])
    return views


def load_scan_pose(path: Path, scan_name: str) -> np.ndarray:
    entries = [entry for entry in ElementTree.parse(path).findall("./MeshGroup/MLMesh")
               if basename(entry.get("filename", "")) == scan_name]
    if len(entries) != 1:
        raise ValueError("Scan file must have a unique pose in the MLP")
    matrix = np.asarray(entries[0].findtext("MLMatrix44").split(), dtype=float).reshape(4, 4)
    if not np.isclose(check_similarity(matrix), 1, rtol=0, atol=1e-6):
        raise ValueError("Expected a metre-preserving scan pose")
    return matrix


def project(points: np.ndarray, view: tuple) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rotation, translation, (model, width, height, parameters) = view
    coordinates = points @ rotation.T + translation
    z = coordinates[:, 2]
    positive = z > 0
    x, y = (coordinates[:, :2] / np.where(positive, z, 1)[:, None]).T
    fx, fy, cx, cy, *distortion = parameters
    if model == "THIN_PRISM_FISHEYE":
        k1, k2, p1, p2, k3, k4, sx, sy = distortion
        radius = np.hypot(x, y)
        theta = np.arctan(radius)
        fisheye_scale = np.divide(theta, radius, out=np.ones_like(radius), where=radius > 0)
        u, v = x * fisheye_scale, y * fisheye_scale
        theta2 = np.square(theta)
        radial = 1 + theta2 * (k1 + theta2 * (k2 + theta2 * (k3 + theta2 * k4)))
        x = u * radial + 2 * p1 * u * v + p2 * (theta2 + 2 * u * u) + sx * theta2
        y = v * radial + 2 * p2 * u * v + p1 * (theta2 + 2 * v * v) + sy * theta2
    x, y = fx * x + cx, fy * y + cy
    inside = positive & (x >= 0) & (x < width) & (y >= 0) & (y < height)
    return x, y, z, inside


def depth_evidence(depth: np.ndarray, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return minimum depth disagreement and foreground margin at 3×3 pixel neighborhoods."""
    center = depth[y, x]
    center_valid = np.isfinite(center) & (center > 0)
    height, width = depth.shape
    nearest_gap = np.full(len(x), np.inf)
    farthest_depth = np.full(len(x), -np.inf)
    for dy in (-1, 0, 1):
        row = np.clip(y + dy, 0, height - 1)
        for dx in (-1, 0, 1):
            samples = depth[row, np.clip(x + dx, 0, width - 1)]
            valid = np.isfinite(samples) & (samples > 0)
            np.minimum(nearest_gap, np.where(valid, np.abs(samples - z), np.inf), out=nearest_gap)
            np.maximum(farthest_depth, np.where(valid, samples, -np.inf), out=farthest_depth)
    margin = np.where(center_valid, z - farthest_depth, -np.inf)
    return nearest_gap, margin


def classify(in_frames: np.ndarray, visible: np.ndarray, foreground: np.ndarray) -> np.ndarray:
    groups = np.full(len(in_frames), 4, dtype=np.uint8)
    groups[(in_frames > 0) & (foreground == in_frames)] = 3
    groups[in_frames == 0] = 0
    groups[visible == 1] = 1
    groups[visible >= 2] = 2
    return groups


def count_views(reference, images, input_views, depth_views, depth_dir, tolerances):
    projected = np.zeros(len(reference), dtype=np.uint16)
    visible = np.zeros((len(tolerances), len(reference)), dtype=np.uint16)
    foreground = np.zeros_like(visible)
    files = {}
    for path in depth_dir.rglob("*"):
        if path.is_file() and path.name in images:
            if path.name in files:
                raise ValueError(f"Duplicate depth file for {path.name}")
            files[path.name] = path
    if files.keys() != set(images):
        raise ValueError(f"Missing depth maps: {sorted(set(images) - files.keys())}")
    per_view = []
    for name in images:
        view = depth_views[name]
        _, width, height, _ = view[2]
        path = files[name]
        if path.stat().st_size != width * height * 4:
            raise ValueError(f"Incorrect raw depth map size: {name}")
        depth = np.fromfile(path, dtype="<f4").reshape(height, width)
        counters = np.zeros((len(tolerances), 2), dtype=np.int64)
        frames = 0
        for offset in range(0, len(reference), BATCH_SIZE):
            points = reference[offset:offset + BATCH_SIZE]
            inside = project(points, input_views[name])[3]
            frames += np.count_nonzero(inside)
            projected[offset:offset + len(points)] += inside
            rows = np.flatnonzero(inside)
            x, y, z, in_depth_frame = project(points[rows], view)
            index = offset + rows[in_depth_frame]
            x = x[in_depth_frame].astype(np.intp)
            y = y[in_depth_frame].astype(np.intp)
            gap, margin = depth_evidence(depth, x, y, z[in_depth_frame])
            for ith, tolerance in enumerate(tolerances):
                agrees = gap <= tolerance
                nearer = margin > tolerance
                visible[ith, index] += agrees
                foreground[ith, index] += nearer
                counters[ith, 0] += np.count_nonzero(agrees)
                counters[ith, 1] += np.count_nonzero(nearer)
        per_view.append({"image": name, "inside_input_frame": int(frames), "depth_sha256": sha256_file(path),
                         "evidence": [{"visibility_tolerance_m": tol, "visible": int(pair[0]),
                                       "nearer_foreground": int(pair[1])} for tol, pair in zip(tolerances, counters)]})
        print(f"Checked reference depth for {name}", flush=True)
    return [classify(projected, v, f) for v, f in zip(visible, foreground)], per_view


def group_records(groups: np.ndarray, covered: np.ndarray | None = None) -> dict:
    counts = np.bincount(groups, minlength=len(GROUPS))
    hits = np.bincount(groups[covered], minlength=len(GROUPS)) if covered is not None else None
    result = {}
    for index, name in enumerate(GROUPS):
        size = int(counts[index])
        row = {"scan_points": size}
        if hits is not None:
            count = int(hits[index])
            row.update(covered=count, missed=size - count, completeness=count / size if size else None)
        result[name] = row
    return result


def quality_rows(prediction_distances: np.ndarray, reference_distances: np.ndarray, thresholds: list[float]) -> list[dict]:
    rows = []
    for threshold in thresholds:
        accurate = int(np.count_nonzero(prediction_distances <= threshold))
        covered = int(np.count_nonzero(reference_distances <= threshold))
        precision = accurate / len(prediction_distances) if len(prediction_distances) else None
        completeness = covered / len(reference_distances) if len(reference_distances) else None
        f_score = None
        if precision is not None and completeness is not None:
            f_score = 2 * precision * completeness / (precision + completeness) if precision + completeness else 0.0
        rows.append({"threshold_m": threshold, "accurate_count": accurate, "covered_count": covered,
                     "accuracy": precision, "completeness": completeness, "f_score": f_score})
    return rows


def visible_prediction_mask(groups: np.ndarray, nearest: np.ndarray, nearest_index: np.ndarray) -> np.ndarray:
    """Retain predictions assigned to the two-view reference and all unsupported predictions."""
    nearby = np.isfinite(nearest)
    keep = np.ones(len(nearest), dtype=bool)
    keep[nearby] = groups[nearest_index[nearby]] == 2
    return keep


def score_visible_region(reference: np.ndarray, groups: np.ndarray, prediction: np.ndarray,
                         nearest: np.ndarray, nearest_index: np.ndarray, thresholds: list[float], bound: float) -> dict:
    """Constrain both directions to the visible reference domain, retaining unsupported predictions."""
    visible = groups == 2
    keep = visible_prediction_mask(groups, nearest, nearest_index)
    scoped_distances = cKDTree(prediction[keep]).query(reference[visible], workers=6, distance_upper_bound=bound)[0]
    return {"reference_count": int(visible.sum()), "prediction_count": int(keep.sum()),
            "excluded_near_unconfirmed_reference_count": int((~keep).sum()),
            "unsupported_prediction_count_kept": int((~np.isfinite(nearest)).sum()),
            "thresholds": quality_rows(nearest[keep], scoped_distances, thresholds)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--scan-pose", required=True, type=Path)
    parser.add_argument("--input-cameras", required=True, type=Path)
    parser.add_argument("--depth-cameras", required=True, type=Path)
    parser.add_argument("--depth-dir", required=True, type=Path)
    parser.add_argument("--run-manifest", required=True, type=Path, help="Previous run JSON containing input_images")
    parser.add_argument("--alignment", required=True, type=Path, help="Previous evaluation's model-to-native-scan matrix")
    parser.add_argument("--prediction", required=True, type=prediction_argument, action="append")
    parser.add_argument("--depth-tolerance", required=True, type=float, action="append")
    parser.add_argument("--threshold", required=True, type=float, action="append")
    parser.add_argument("--samples", type=int, default=500_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--visible-score", action="store_true", help="Add bidirectional scores on the two-view region")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    thresholds = sorted(set(args.threshold))
    tolerances = sorted(set(args.depth_tolerance))
    if not all(np.isfinite(value) and value > 0 for value in thresholds + tolerances):
        parser.error("All tolerances and thresholds must be finite and positive")
    if args.samples < 1 or args.seed < 0 or len({name for name, _ in args.prediction}) != len(args.prediction):
        parser.error("Positive sampling count, nonnegative seed and unique prediction labels required")
    inputs = json.loads(args.run_manifest.read_text(encoding="utf-8"))["input_images"]
    images = sorted(basename(name) for name in inputs)
    scan_to_world = load_scan_pose(args.scan_pose, args.reference.name)
    matrix = np.asarray(json.loads(args.alignment.read_text(encoding="utf-8")), dtype=float)
    check_similarity(matrix)
    input_views = load_views(args.input_cameras, scan_to_world)
    depth_views = load_views(args.depth_cameras, scan_to_world)
    if not images or len(set(images)) != len(images) or not set(images) <= input_views.keys() & depth_views.keys():
        parser.error("Run image names must be unique and match both camera models")
    reference, info = load_samples(args.reference, args.samples, args.seed)
    if info["kind"] != "point_cloud":
        parser.error("Reference must be a laser point cloud")
    classes, per_view = count_views(reference, images, input_views, depth_views, args.depth_dir, tolerances)
    reports = [{"depth_tolerance_m": tol, "scan_groups": group_records(groups), "predictions": []}
               for groups, tol in zip(classes, tolerances)]
    bound = np.nextafter(max(thresholds), np.inf)
    reference_tree = cKDTree(reference) if args.visible_score else None
    for label, path in args.prediction:
        points, prediction = load_samples(path, args.samples, args.seed + 1, transform=matrix)
        distances = cKDTree(points).query(reference, workers=6, distance_upper_bound=bound)[0]
        if reference_tree is not None:
            nearest, nearest_index = reference_tree.query(points, workers=6, distance_upper_bound=bound)
        for report, groups in zip(reports, classes):
            rows = []
            for threshold in thresholds:
                covered = distances <= threshold
                hits = int(np.count_nonzero(covered))
                rows.append({"threshold_m": threshold, "full_scan_covered": hits, "full_scan_missed": len(reference) - hits,
                             "groups": group_records(groups, covered)})
            record = {"label": label, **prediction, "thresholds": rows}
            if reference_tree is not None:
                record["full_scan_scores"] = quality_rows(nearest, distances, thresholds)
                record["visible_region_scores"] = score_visible_region(reference, groups, points, nearest,
                                                                        nearest_index, thresholds, bound)
            report["predictions"].append(record)
        print(f"Scored {label}", flush=True)
    published = {"schema_version": 1, "reference": info, "image_count": len(images), "images": images,
                 "prediction_alignment_sha256": sha256_file(args.alignment), "scan_pose_sha256": sha256_file(args.scan_pose),
                 "camera_files": {kind: {name: sha256_file(folder / name) for name in ("cameras.txt", "images.txt")}
                                  for kind, folder in (("input", args.input_cameras), ("depth", args.depth_cameras))},
                 "run_manifest_sha256": sha256_file(args.run_manifest), "mesh_samples": args.samples, "seed": args.seed,
                 "depth_neighborhood_px": 3, "views": per_view, "visibility_results": reports}
    if args.visible_score:
        published["visible_score_protocol"] = {
            "reference_region": "groups visible in at least two input photographs",
            "prediction_region": "exclude samples whose closest reference within the maximum threshold is outside the region; retain unsupported samples as false positives",
            "assignment_limit_m": max(thresholds),
        }
    args.output.write_text(json.dumps(published, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
