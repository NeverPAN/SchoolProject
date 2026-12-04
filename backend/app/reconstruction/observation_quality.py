"""Low-cost indicators of missing evidence before texturing."""
from __future__ import annotations

from pathlib import Path

import numpy as np


def valid_depth_fraction(path: Path) -> float:
    header = bytearray()
    with path.open("rb") as stream:
        while header.count(b"&") < 3:
            byte = stream.read(1)
            if not byte or len(header) > 120:
                raise ValueError("Invalid COLMAP depth map header")
            header.extend(byte)
    width, height, channels = (int(x) for x in header.rstrip(b"&").split(b"&"))
    if min(width, height) <= 0 or channels != 1 or path.stat().st_size != len(header) + width * height * 4:
        raise ValueError("Invalid COLMAP depth map size")
    depths = np.memmap(path, dtype="<f4", mode="r", offset=len(header), shape=(width * height,))
    sampled = depths[::127]
    return float((np.isfinite(sampled) & (sampled > 0)).mean())


def observation_quality(model: Path, dense: Path, submitted: int, check_cancel) -> dict:
    with (model / "images.bin").open("rb") as stream:
        header = stream.read(8)
    if len(header) != 8:
        raise ValueError("Invalid number of registered images")
    registered = int.from_bytes(header, "little")
    report = {"registered_images": registered, "submitted_images": submitted}
    warnings = []
    if submitted > 0 and registered / submitted < .85:
        warnings.append(f"仅注册 {registered}/{submitted} 张照片，部分拍摄区域可能缺失。")
    maps = sorted((dense / "stereo" / "depth_maps").glob("*.geometric.bin"))
    if maps:
        samples = [maps[i] for i in np.linspace(0, len(maps) - 1, min(12, len(maps)), dtype=int)]
        fractions = []
        for path in samples:
            check_cancel()
            fractions.append(valid_depth_fraction(path))
        median = float(np.median(fractions))
        report.update(sampled_depth_views=len(samples), median_valid_depth_fraction=median)
        if median < .25:
            warnings.append(f"几何深度有效比例的中位数约 {median:.0%}，弱纹理或重叠不足的区域可能缺面。")
    if warnings:
        report["warning"] = "".join(warnings)
    return report
