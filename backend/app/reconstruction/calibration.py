"""Conservative choice of a shared camera calibration using withheld tracks."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from app.reconstruction.camera_model import opencv_camera_row


def _convert(run, source: Path, target: Path) -> None:
    target.mkdir()
    run(["model_converter", "--input_path", str(source), "--output_path", str(target), "--output_type", "TXT"])


def _adjust(run, source: Path, target: Path) -> None:
    target.mkdir()
    run(["bundle_adjuster", "--input_path", str(source), "--output_path", str(target),
         "--BundleAdjustment.max_num_iterations", "100", "--BundleAdjustment.refine_principal_point", "1",
         "--BundleAdjustment.min_num_residuals_for_cpu_multi_threading", "10000000"])


def _camera(path: Path):
    row, = [line.split() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
    _, model, width, height, *params = row
    if model not in ("SIMPLE_RADIAL", "OPENCV"):
        raise ValueError(f"Unsupported camera model: {model}")
    if model == "SIMPLE_RADIAL":
        f, cx, cy, k = map(float, params)
        params = [f, f, cx, cy, k, 0, 0, 0]
    fx, fy, cx, cy, *distortion = map(float, params)
    intrinsic = np.array([[fx, 0., cx], [0., fy, cy], [0., 0., 1.]])
    return intrinsic, np.asarray(distortion), (int(width), int(height))


def _bounded_camera(model, original) -> bool:
    intrinsic, distortion, (width, height) = model
    baseline = original[0]
    fx, fy = intrinsic.diagonal()[:2]
    cx, cy = intrinsic[:2, 2]
    if (not np.isfinite(intrinsic).all() or not np.isfinite(distortion).all()
            or not (0.8 < fx / baseline[0, 0] < 1.2 and 0.8 < fy / baseline[1, 1] < 1.2)
            or not (0.85 < fx / fy < 1.15)
            or abs(cx - baseline[0, 2]) > width * .10 or abs(cy - baseline[1, 2]) > height * .10):
        return False
    x, y = np.meshgrid(np.linspace(-cx / fx, (width - cx) / fx, 32),
                       np.linspace(-cy / fy, (height - cy) / fy, 32))
    k1, k2, p1, p2 = distortion
    radius = x*x + y*y
    radial = 1 + radius * (k1 + radius*k2)
    slope = 2 * (k1 + 2*k2*radius)
    xx = radial + slope*x*x + 2*p1*y + 6*p2*x
    yy = radial + slope*y*y + 6*p1*y + 2*p2*x
    xy = slope*x*y + 2*p1*x + 2*p2*y
    return bool(np.min(xx*yy - xy*xy) > .2 and np.min(xx) > .2)


def _image_records(path: Path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip() and not line.lstrip().startswith("#"):
                yield line, next(stream, "").split()


def _poses(path: Path):
    poses = {}
    for line, _ in _image_records(path):
        image_id, qw, qx, qy, qz, tx, ty, tz, _, name = line.split(maxsplit=9)
        rotation = Rotation.from_quat([float(t) for t in (qx, qy, qz, qw)]).as_matrix()
        translation = np.array([float(t) for t in (tx, ty, tz)])
        pose = np.column_stack([rotation, translation])
        poses[int(image_id)] = (pose, -rotation.T @ translation, name.strip())
    return poses


def _withhold(source: Path, target: Path):
    points = source / "points3D.txt"
    with points.open(encoding="utf-8") as stream:
        eligible = [int(fields[0]) for line in stream if len(fields := line.split()) >= 16 and fields[0] != "#"]
    if len(eligible) < 600:
        return {}
    selected = set(np.random.default_rng(0).choice(sorted(eligible), size=min(1024, len(eligible)//8), replace=False))
    observations = defaultdict(list)
    with (target / "images.txt").open("w", encoding="utf-8") as output:
        for line, values in _image_records(source / "images.txt"):
            image_id = int(line.split(maxsplit=1)[0])
            for index in range(2, len(values), 3):
                point = int(values[index])
                if point in selected:
                    observations[point].append((image_id, [float(values[index-2]), float(values[index-1])]))
                    values[index] = "-1"
            output.write(line + " ".join(values) + "\n")
    with points.open(encoding="utf-8") as stream, (target / "points3D.txt").open("w", encoding="utf-8") as output:
        for line in stream:
            if not line.strip() or line.lstrip().startswith("#") or int(line.split(maxsplit=1)[0]) not in selected:
                output.write(line)
    return observations


def _rays(poses, observations):
    for track in observations.values():
        if len(track) < 4:
            continue
        ids, pixels = zip(*track)
        centers = np.array([poses[i][1] for i in ids])
        first, second = np.unravel_index(np.linalg.norm(centers[:, None] - centers, axis=-1).argmax(), (len(ids), len(ids)))
        if first != second:
            yield ids, np.asarray(pixels), first, second


def _triangulate(ids, pixels, first, second, poses, intrinsic, distortion):
    normalized = cv2.undistortPoints(pixels[[first, second], None, :], intrinsic, distortion).reshape(2, 2)
    if not np.isfinite(normalized).all():
        return None
    constraints = []
    for index, (x, y) in zip((first, second), normalized):
        matrix = poses[ids[index]][0]
        constraints.extend((x*matrix[2] - matrix[0], y*matrix[2] - matrix[1]))
    _, _, vh = np.linalg.svd(constraints, full_matrices=False)
    xyz = vh[-1]
    return xyz / xyz[3] if abs(xyz[3]) >= 1e-12 else None


def _errors(rays, poses, camera):
    intrinsic, distortion, _ = camera
    errors = defaultdict(list)
    for ids, pixels, first, second in rays:
        xyz = _triangulate(ids, pixels, first, second, poses, intrinsic, distortion)
        for index, (image_id, pixel) in enumerate(zip(ids, pixels)):
            if index in (first, second):
                continue
            if xyz is None:
                errors[image_id].append(50.)
                continue
            xyz_camera = poses[image_id][0] @ xyz
            value = 50.
            if xyz_camera[2] > 0:
                projection, _ = cv2.projectPoints(xyz_camera[None, :], np.zeros(3), np.zeros(3), intrinsic, distortion)
                distance = float(np.linalg.norm(projection.reshape(2) - pixel))
                if np.isfinite(distance):
                    value = min(distance, 50.)
            errors[image_id].append(value)
    return errors


def _compare_errors(before, after, tracks):
    views = sorted(i for i in before.keys() & after.keys() if len(before[i]) == len(after[i]) and len(before[i]) >= 12)
    if len(views) < 6:
        return {"accepted": False, "reason": "insufficient_validation_views", "held_out_tracks": tracks}
    base = np.array([np.median(before[i]) for i in views])
    trial = np.array([np.median(after[i]) for i in views])
    original, candidate = map(float, (np.median(base), np.median(trial)))
    improved = float(np.mean(trial < base))
    guard = np.quantile(trial - base, .9) <= .15
    accepted = bool(original - candidate >= .08 and candidate <= original*.85 and improved >= .70 and guard)
    return {"accepted": accepted, "reason": "validated" if accepted else "held_out_error",
            "held_out_tracks": tracks, "validation_views": len(views), "original_median_px": original,
            "candidate_median_px": candidate, "improved_view_fraction": improved}


def select_calibration(model: Path, output: Path, run, check_cancel):
    """Return the selected model and a JSON-safe report. COLMAP calls use the Worker adapter."""
    with (model / "cameras.bin").open("rb") as stream:
        header = stream.read(16)
    if len(header) != 16 or int.from_bytes(header[:8], "little") != 1 or int.from_bytes(header[12:], "little") != 2:
        return model, {"accepted": False, "reason": "requires_shared_simple_radial"}
    with (model / "images.bin").open("rb") as stream:
        if int.from_bytes(stream.read(8), "little") < 10:
            return model, {"accepted": False, "reason": "insufficient_registered_views"}
    with TemporaryDirectory(prefix="calibration-", dir=output.parent) as directory:
        work = Path(directory)
        original = work / "original"
        training = work / "training"
        training.mkdir()
        _convert(run, model, original)
        source_camera = _camera(original / "cameras.txt")
        converted_camera = opencv_camera_row((original / "cameras.txt").read_text(encoding="utf-8"))
        tracks = _withhold(original, training)
        if not tracks:
            return model, {"accepted": False, "reason": "insufficient_tracks"}
        for filename in ("rigs.txt", "frames.txt"):
            if (original / filename).is_file():
                copy2(original / filename, training / filename)
        (training / "cameras.txt").write_text(converted_camera, encoding="utf-8")
        trained, trial_text = work / "fit", work / "validation"
        _adjust(run, training, trained)
        _convert(run, trained, trial_text)
        trial_camera = _camera(trial_text / "cameras.txt")
        before = _poses(original / "images.txt")
        after = _poses(trial_text / "images.txt")
        if not _bounded_camera(trial_camera, source_camera) or before.keys() != after.keys():
            return model, {"accepted": False, "reason": "invalid_candidate_calibration"}
        check_cancel()
        rays = list(_rays(before, tracks))
        report = _compare_errors(_errors(rays, before, source_camera), _errors(rays, after, trial_camera), len(rays))
        if not report["accepted"]:
            return model, report
        check_cancel()
        (original / "cameras.txt").write_text(converted_camera, encoding="utf-8")
        refined, final_text = work / "refined", work / "final"
        _adjust(run, original, refined)
        _convert(run, refined, final_text)
        if (not _bounded_camera(_camera(final_text / "cameras.txt"), source_camera)
                or _poses(final_text / "images.txt").keys() != before.keys()):
            return model, {**report, "accepted": False, "reason": "invalid_full_fit"}
        check_cancel()
        refined.rename(output)
        return output, report
