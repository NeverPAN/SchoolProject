"""Export 2- and 1-source depths from one captured sweep, then run COLMAP fusion and Poisson."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from time import perf_counter

import numpy as np

from evaluate_eth3d_filter import read_failures, same_sweep_masks, SUPPORT_RULE
from evaluate_geometry import sha256_file


def read_float_map(path: Path, channels: int) -> np.ndarray:
    width, height, depth, data = path.read_bytes().split(b"&", 3)
    if int(depth) != channels:
        raise ValueError(f"Expected {channels} channels in {path}")
    return np.frombuffer(data, dtype="<f4").reshape(channels, int(height), int(width))


def write_float_map(path: Path, data: np.ndarray) -> None:
    channels, height, width = data.shape
    with path.open("wb") as stream:
        stream.write(f"{width}&{height}&{channels}&".encode("ascii"))
        stream.write(data.astype("<f4", copy=False).tobytes())


def paired_maps(before_depth, after_depth, before_normal, after_normal, failures):
    valid, keep, rescues = same_sweep_masks(before_depth[0], after_depth[0], failures)
    if before_normal.shape != after_normal.shape or before_normal.shape != (3, *keep.shape):
        raise ValueError("The normal and depth dimensions differ")
    enough_sources = np.count_nonzero(failures == 0, axis=0) >= 2
    if not np.array_equal(after_normal, np.where(enough_sources, before_normal, 0), equal_nan=True):
        raise ValueError("The recorded normals do not reproduce the actual filtered normal map")
    rescued = rescues[SUPPORT_RULE]
    return (np.where(rescued, before_depth, after_depth), np.where(rescued, before_normal, after_normal),
            {"valid_before": int(valid.sum()), "support_2": int(keep.sum()), "added_with_support_1": int(rescued.sum())})


def _run(executable: Path, log: Path, options: list[str]) -> dict:
    command = [str(executable), *options]
    start = perf_counter()
    with log.open("wb") as output:
        subprocess.run(command, cwd=log.parent, stdout=output, stderr=subprocess.STDOUT, check=True)
    return {"arguments": options, "seconds": perf_counter() - start}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--cameras", type=Path, required=True)
    parser.add_argument("--colmap", type=Path, required=True)
    parser.add_argument("--edge", type=int, choices=(1200, 1600), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.colmap = args.colmap.resolve(strict=True)
    capture = args.capture / "dense"
    trace = args.capture / "trace"
    images = (capture / "stereo/fusion.cfg").read_text(encoding="utf-8").split()
    if len(images) != 14 or len(set(images)) != 14 or not (args.capture / "capture-complete").is_file():
        parser.error("Expected one complete 14-view capture")
    args.output.mkdir(parents=True, exist_ok=False)
    arms = {support: args.output / f"support-{support}" for support in (2, 1)}
    for work in arms.values():
        for name in ("depth_maps", "normal_maps"):
            (work / "dense/stereo" / name).mkdir(parents=True, exist_ok=True)
        for name in ("images", "sparse"):
            shutil.copytree(capture / name, work / "dense" / name)
        shutil.copytree(args.cameras, work / "dense-camera-txt")
        shutil.copy2(capture / "stereo/fusion.cfg", work / "dense/stereo/fusion.cfg")

    pairs = []
    for name in images:
        map_name = f"{name}.geometric.bin"
        post_depth = capture / "stereo/depth_maps" / map_name
        post_normal = capture / "stereo/normal_maps" / map_name
        pre_depth = trace / f"{name}.pre.bin"
        pre_normal = trace / f"{name}.pre-normal.bin"
        failures = trace / f"{name}.failures.bin"
        depth, normal, counts = paired_maps(read_float_map(pre_depth, 1), read_float_map(post_depth, 1),
                                           read_float_map(pre_normal, 3), read_float_map(post_normal, 3),
                                           read_failures(failures))
        shutil.copy2(post_depth, arms[2] / "dense/stereo/depth_maps" / map_name)
        shutil.copy2(post_normal, arms[2] / "dense/stereo/normal_maps" / map_name)
        write_float_map(arms[1] / "dense/stereo/depth_maps" / map_name, depth)
        write_float_map(arms[1] / "dense/stereo/normal_maps" / map_name, normal)
        pairs.append({"image": name, **counts,
                      "capture_sha256": {key: sha256_file(path) for key, path in
                                         (("pre_depth", pre_depth), ("pre_normal", pre_normal), ("failures", failures),
                                          ("post_depth", post_depth), ("post_normal", post_normal))},
                      "relaxed_normal_sha256": sha256_file(arms[1] / "dense/stereo/normal_maps" / map_name)})

    runs = {}
    for support, work in arms.items():
        print(f"{args.edge} px, support {support}: COLMAP fusion and Poisson", flush=True)
        fusion = _run(args.colmap, work / "fusion.log", [
            "stereo_fusion", "--workspace_path", "dense", "--workspace_format", "COLMAP",
            "--input_type", "geometric", "--output_path", "fused.ply",
            "--StereoFusion.max_image_size", str(args.edge), "--StereoFusion.min_num_pixels", "3",
            "--StereoFusion.num_threads", "1",
        ])
        mesh = _run(args.colmap, work / "poisson.log", [
            "poisson_mesher", "--input_path", "fused.ply", "--output_path", "mesh.ply",
            "--PoissonMeshing.depth", "9", "--PoissonMeshing.trim", "10", "--PoissonMeshing.num_threads", "4",
        ])
        runs[str(support)] = {"fusion": fusion, "poisson": mesh}
    report = {"edge": args.edge, "colmap_sha256": sha256_file(args.colmap),
              "capture_binary_sha256": (args.capture.parent / "paired-binary.sha256").read_text(encoding="ascii").split()[0],
              "pairs": pairs, "runs": runs}
    (args.output / "run.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
