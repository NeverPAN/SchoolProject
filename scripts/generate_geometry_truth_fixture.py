"""生成几何质量评测所用的等面积平面真值与有已知误差的预测网格。"""
from __future__ import annotations

import argparse
from pathlib import Path

import trimesh


def panel(x: float) -> trimesh.Trimesh:
    return trimesh.Trimesh(vertices=[[x, 0, 0], [x + 1, 0, 0], [x + 1, 1, 0], [x, 1, 0]],
                           faces=[[0, 1, 2], [0, 2, 3]], process=False)


def generate(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    # 表面积相同，三角形数量故意不同，用来检出按面数加权的错误。
    left, right, unrelated = panel(0), panel(3).subdivide(), panel(6).subdivide().subdivide()
    reference = trimesh.util.concatenate([left, right])
    cases = {
        "reference": reference,
        "perfect": reference.copy(),
        "missing": left,
        "extra": trimesh.util.concatenate([left, right, unrelated]),
        "mixed": trimesh.util.concatenate([left, unrelated]),
        "shifted": reference.copy(),
    }
    cases["shifted"].apply_translation([0, 0, 0.1])
    for name, mesh in cases.items():
        mesh.export(directory / f"{name}.ply")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    generate(parser.parse_args().out)
