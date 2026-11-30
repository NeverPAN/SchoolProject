"""固定坐标系下的独立几何质量评测。只读取本地几何文件。"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import scipy
import trimesh
from scipy.spatial import cKDTree


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def check_similarity(matrix: np.ndarray) -> float:
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all() or not np.allclose(
        matrix[3], [0, 0, 0, 1], rtol=0, atol=1e-9,
    ):
        raise ValueError("对齐矩阵须为有限的 4×4 齐次矩阵，最后一行为 [0, 0, 0, 1]")
    linear = matrix[:3, :3]
    scale = float(np.linalg.norm(linear[:, 0]))
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("对齐矩阵的统一尺度须为正数")
    rotation = linear / scale
    if not np.allclose(rotation.T @ rotation, np.eye(3), rtol=0, atol=1e-6) or np.linalg.det(rotation) <= 0:
        raise ValueError("对齐仅支持统一正尺度、旋转和平移")
    return scale


def load_samples(path: Path, count: int, seed: int, *, transform: np.ndarray | None = None,
                 bounds: np.ndarray | None = None) -> tuple[np.ndarray, dict]:
    if path.suffix.lower() not in {".ply", ".glb", ".obj", ".stl"}:
        raise ValueError(f"不支持的几何文件格式：{path.name}")
    scene = trimesh.load_scene(path, process=False)
    parts = scene.dump()  # 场景节点变换须烘焙，GLB 中每个 primitive 才会落在正确位置。
    if not parts or any(not np.isfinite(part.vertices).all() for part in parts):
        raise ValueError(f"几何为空或含非有限坐标：{path.name}")
    if all(isinstance(part, trimesh.Trimesh) and len(part.faces) for part in parts):
        mesh = trimesh.util.concatenate(parts)
        area = float(mesh.area)
        if not np.isfinite(area) or area <= 0:
            raise ValueError(f"网格没有有效的表面积：{path.name}")
        points, _ = trimesh.sample.sample_surface(mesh, count, seed=seed)
        if transform is not None:
            area *= float(np.linalg.norm(transform[:3, 0])) ** 2
        geometry = {"kind": "mesh", "triangles": len(mesh.faces), "sample_seed": seed,
                    "surface_area": area, "nominal_sample_spacing": float(np.sqrt(area / count))}
    elif all(isinstance(part, trimesh.PointCloud) for part in parts):
        points = np.vstack([part.vertices for part in parts])
        geometry = {"kind": "point_cloud", "input_points": len(points)}
    else:
        raise ValueError(f"需要纯三角网格或纯点云：{path.name}")
    if transform is not None:
        points = points @ transform[:3, :3].T + transform[:3, 3]
    if not np.isfinite(points).all():
        raise ValueError(f"采样或对齐后的坐标超出有效范围：{path.name}")
    total = len(points)
    if bounds is not None:
        points = points[((points >= bounds[:3]) & (points <= bounds[3:])).all(axis=1)]
    if not len(points):
        raise ValueError(f"评测区域内没有点或曲面样本：{path.name}")
    return points, {"file": path.name, "sha256": sha256_file(path), **geometry,
                    "sample_count_before_scope": total, "sample_count": len(points)}


def distance_summary(distances: np.ndarray) -> dict:
    median, p95 = np.percentile(distances, [50, 95])
    return {"mean": float(distances.mean()), "median": float(median), "p95": float(p95)}


def score(prediction: np.ndarray, reference: np.ndarray, reference_tree: cKDTree, thresholds: list[float]) -> dict:
    pred_to_ref = reference_tree.query(prediction)[0]
    ref_to_pred = cKDTree(prediction).query(reference)[0]
    rows = []
    for threshold in thresholds:
        correct = int(np.count_nonzero(pred_to_ref <= threshold))
        covered = int(np.count_nonzero(ref_to_pred <= threshold))
        accuracy = correct / len(prediction)
        completeness = covered / len(reference)
        f_score = 2 * accuracy * completeness / (accuracy + completeness) if accuracy + completeness else 0.0
        rows.append({"threshold": threshold, "accurate_count": correct, "covered_count": covered,
                     "accuracy": accuracy, "completeness": completeness, "f_score": f_score})
    return {"threshold_metrics": rows, "prediction_to_reference": distance_summary(pred_to_ref),
            "reference_to_prediction": distance_summary(ref_to_pred)}


def prediction_argument(value: str) -> tuple[str, Path]:
    label, separator, path = value.partition("=")
    if not separator or not label.strip() or not path:
        raise argparse.ArgumentTypeError("预测参数使用 标签=文件路径")
    return label, Path(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path, help="独立参考几何")
    parser.add_argument("--reference-id", required=True, help="参考几何来源或测量记录")
    parser.add_argument("--prediction", required=True, action="append", type=prediction_argument, metavar="LABEL=PATH")
    parser.add_argument("--unit", required=True, choices=("m", "cm", "mm", "model_unit"), help="参考坐标和阈值的单位")
    parser.add_argument("--threshold", type=float, required=True, action="append", help="正距离阈值，可重复")
    parser.add_argument("--samples", type=int, default=200_000, help="每个网格的面积均匀采样数")
    parser.add_argument("--seed", type=int, default=42, help="参考网格种子，预测网格统一使用 seed+1")
    alignment = parser.add_mutually_exclusive_group(required=True)
    alignment.add_argument("--already-aligned", action="store_true", help="确认参考和预测共用坐标与单位")
    alignment.add_argument("--alignment", type=Path, help="预测到参考坐标的固定 4×4 相似变换 JSON")
    parser.add_argument("--bounds", nargs=6, type=float, metavar="N", help="参考坐标下 Xmin Ymin Zmin Xmax Ymax Zmax")
    parser.add_argument("--output", type=Path, help="另存 JSON 报告，默认向标准输出写入")
    args = parser.parse_args()
    try:
        if args.samples < 1 or args.seed < 0:
            raise ValueError("采样数须为正整数，种子须为非负整数")
        thresholds = sorted(set(args.threshold))
        if not all(np.isfinite(value) and value > 0 for value in thresholds):
            raise ValueError("距离阈值须为有限正数")
        if len({label for label, _ in args.prediction}) != len(args.prediction):
            raise ValueError("预测标签须唯一")
        bounds = np.asarray(args.bounds) if args.bounds is not None else None
        if bounds is not None and (not np.isfinite(bounds).all() or (bounds[:3] >= bounds[3:]).any()):
            raise ValueError("评测区域各轴须为有限坐标且下界小于上界")
        input_paths = [args.reference, *(path for _, path in args.prediction)]
        transform = None
        alignment_record = {"kind": "already_aligned", "matrix": np.eye(4).tolist(), "scale": 1.0}
        if args.alignment is not None:
            input_paths.append(args.alignment)
            transform = np.asarray(json.loads(args.alignment.read_text(encoding="utf-8")), dtype=float)
            scale = check_similarity(transform)
            alignment_record = {"kind": "fixed_similarity", "matrix": transform.tolist(), "scale": scale,
                                "sha256": sha256_file(args.alignment)}
        if args.output and args.output.resolve() in {path.resolve() for path in input_paths}:
            raise ValueError("报告输出不可覆盖输入文件")
        reference, reference_info = load_samples(args.reference, args.samples, args.seed, bounds=bounds)
        reference_tree = cKDTree(reference)
        predictions = []
        for label, path in args.prediction:
            points, info = load_samples(path, args.samples, args.seed + 1, transform=transform, bounds=bounds)
            predictions.append({"label": label, **info, **score(points, reference, reference_tree, thresholds)})
        report = {"schema_version": 1, "method": "bidirectional Euclidean nearest sampled point",
                  "versions": {"numpy": np.__version__, "scipy": scipy.__version__, "trimesh": trimesh.__version__},
                  "unit": args.unit, "thresholds": thresholds, "mesh_samples": args.samples, "seed": args.seed,
                  "bounds": args.bounds, "alignment": alignment_record,
                  "reference": {"id": args.reference_id, **reference_info}, "predictions": predictions}
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(payload, encoding="utf-8")
        else:
            print(payload, end="")
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
