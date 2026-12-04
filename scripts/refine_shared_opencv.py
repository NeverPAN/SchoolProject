"""Refine one shared SIMPLE_RADIAL camera in an existing COLMAP sparse model."""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def opencv_camera_row(camera_table: str) -> str:
    rows = [row.split() for row in camera_table.splitlines() if row.strip() and not row.lstrip().startswith("#")]
    if len(rows) != 1 or len(rows[0]) != 8 or rows[0][1] != "SIMPLE_RADIAL":
        raise ValueError("Expected one shared SIMPLE_RADIAL camera in the sparse model")
    camera_id, _, width, height, focal, principal_x, principal_y, radial = rows[0]
    values = [float(value) for value in (focal, principal_x, principal_y, radial)]
    if int(camera_id) < 0 or min(int(width), int(height)) <= 0 or not all(map(math.isfinite, values)) or values[0] <= 0:
        raise ValueError("Invalid SIMPLE_RADIAL calibration")
    return f"{camera_id} OPENCV {width} {height} {focal} {focal} {principal_x} {principal_y} {radial} 0 0 0\n"


def refine_sparse_model(colmap_bin: str, input_path: Path, output_path: Path) -> None:
    source = input_path.resolve(strict=True)
    target = output_path.resolve()
    if not source.is_dir() or target.is_relative_to(source):
        raise ValueError("Use a separate output directory outside the input model")
    if target.exists() or output_path.is_symlink():
        raise FileExistsError(f"Output path already exists: {output_path}")

    with TemporaryDirectory(prefix="opencv-refine-", dir=target.parent) as temporary:
        work = Path(temporary)
        converted = work / "text"
        refined = work / "sparse"
        converted.mkdir()
        refined.mkdir()
        subprocess.run(
            [colmap_bin, "model_converter", "--input_path", str(source), "--output_path",
             str(converted), "--output_type", "TXT"], check=True,
        )
        cameras = converted / "cameras.txt"
        cameras.write_text(opencv_camera_row(cameras.read_text(encoding="utf-8")), encoding="utf-8")
        subprocess.run(
            [colmap_bin, "bundle_adjuster", "--input_path", str(converted), "--output_path", str(refined),
             "--BundleAdjustment.max_num_iterations", "100", "--BundleAdjustment.refine_principal_point", "1",
             "--BundleAdjustment.min_num_residuals_for_cpu_multi_threading", "10000000"],
            check=True,
        )
        for filename in ("cameras.bin", "images.bin", "points3D.bin"):
            path = refined / filename
            if not path.is_file() or path.stat().st_size == 0:
                raise ValueError(f"Bundle adjustment did not produce {filename}")
        refined.rename(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Existing COLMAP sparse model directory")
    parser.add_argument("--output", required=True, type=Path, help="New directory under an existing parent")
    parser.add_argument("--colmap-bin", default=os.environ.get("COLMAP_BIN", "colmap"))
    args = parser.parse_args()
    try:
        refine_sparse_model(args.colmap_bin, args.input, args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
