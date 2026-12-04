"""Shared COLMAP camera initialization for offline tools and the Worker."""
from __future__ import annotations

import math
from pathlib import Path


def opencv_camera_row(camera_table: str) -> str:
    rows = [row.split() for row in camera_table.splitlines() if row.strip() and not row.lstrip().startswith("#")]
    if len(rows) != 1 or len(rows[0]) != 8 or rows[0][1] != "SIMPLE_RADIAL":
        raise ValueError("Expected one shared SIMPLE_RADIAL camera in the sparse model")
    camera_id, _, width, height, focal, principal_x, principal_y, radial = rows[0]
    values = [float(value) for value in (focal, principal_x, principal_y, radial)]
    if int(camera_id) < 0 or min(int(width), int(height)) <= 0 or not all(map(math.isfinite, values)) or values[0] <= 0:
        raise ValueError("Invalid SIMPLE_RADIAL calibration")
    return f"{camera_id} OPENCV {width} {height} {focal} {focal} {principal_x} {principal_y} {radial} 0 0 0\n"


def _record_count(path: Path) -> int:
    try:
        with path.open("rb") as stream:
            header = stream.read(8)
    except OSError:
        return 0
    return int.from_bytes(header, "little") if len(header) == 8 else 0


def select_sparse_model(folder: Path, fallback: Path) -> tuple[Path, list[dict]]:
    """Prefer the connected reconstruction with the broadest registered image set."""
    models = []
    for path in sorted(folder.iterdir()):
        if not path.is_dir() or not _record_count(path / "cameras.bin"):
            continue
        registered = _record_count(path / "images.bin")
        points = _record_count(path / "points3D.bin")
        if registered and points:
            models.append({"model": path.name, "registered_images": registered, "points": points})
    if not models:
        return fallback, []
    best = max(models, key=lambda model: (model["registered_images"], model["points"]))
    return folder / best["model"], models
