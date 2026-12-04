"""Shared COLMAP camera initialization for offline tools and the Worker."""
from __future__ import annotations

import math


def opencv_camera_row(camera_table: str) -> str:
    rows = [row.split() for row in camera_table.splitlines() if row.strip() and not row.lstrip().startswith("#")]
    if len(rows) != 1 or len(rows[0]) != 8 or rows[0][1] != "SIMPLE_RADIAL":
        raise ValueError("Expected one shared SIMPLE_RADIAL camera in the sparse model")
    camera_id, _, width, height, focal, principal_x, principal_y, radial = rows[0]
    values = [float(value) for value in (focal, principal_x, principal_y, radial)]
    if int(camera_id) < 0 or min(int(width), int(height)) <= 0 or not all(map(math.isfinite, values)) or values[0] <= 0:
        raise ValueError("Invalid SIMPLE_RADIAL calibration")
    return f"{camera_id} OPENCV {width} {height} {focal} {focal} {principal_x} {principal_y} {radial} 0 0 0\n"
