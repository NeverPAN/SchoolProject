from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import refine_shared_opencv as tool


SIMPLE_RADIAL = "# camera table\n7 SIMPLE_RADIAL 6048 4032 3395.25 3024 2016 -0.05\n"


def test_single_shared_camera_retains_the_lens_initialization():
    assert tool.opencv_camera_row(SIMPLE_RADIAL) == (
        "7 OPENCV 6048 4032 3395.25 3395.25 3024 2016 -0.05 0 0 0\n"
    )


@pytest.mark.parametrize("table", [
    SIMPLE_RADIAL + "8 SIMPLE_RADIAL 6048 4032 3395.25 3024 2016 -0.05\n",
    SIMPLE_RADIAL.replace("SIMPLE_RADIAL", "OPENCV"),
    SIMPLE_RADIAL.replace("3395.25", "nan"),
    SIMPLE_RADIAL.replace("3395.25", "0"),
])
def test_rejects_unsupported_or_invalid_calibration(table):
    with pytest.raises(ValueError, match="SIMPLE_RADIAL"):
        tool.opencv_camera_row(table)


@pytest.mark.parametrize("failure", [None, "engine", "incomplete"])
def test_sparse_model_only_publishes_complete_output(tmp_path, monkeypatch, failure):
    source = tmp_path / "source"
    source.mkdir()
    source_file = source / "cameras.txt"
    source_file.write_text(SIMPLE_RADIAL)
    target = tmp_path / "refined"
    steps = []

    def engine(args, *, check):
        assert check
        steps.append(args[1])
        output = Path(args[args.index("--output_path") + 1])
        if args[1] == "model_converter":
            assert Path(args[args.index("--input_path") + 1]) == source
            (output / "cameras.txt").write_text(SIMPLE_RADIAL)
            return
        converted_cameras = Path(args[args.index("--input_path") + 1]) / "cameras.txt"
        assert converted_cameras.read_text() == tool.opencv_camera_row(SIMPLE_RADIAL)
        assert args[args.index("--BundleAdjustment.refine_principal_point") + 1] == "1"
        (output / "cameras.bin").write_bytes(b"cameras")
        if failure == "engine":
            raise subprocess.CalledProcessError(1, args)
        (output / "images.bin").write_bytes(b"images")
        if failure != "incomplete":
            (output / "points3D.bin").write_bytes(b"points")

    monkeypatch.setattr(tool.subprocess, "run", engine)
    if failure == "engine":
        with pytest.raises(subprocess.CalledProcessError):
            tool.refine_sparse_model("colmap", source, target)
    elif failure == "incomplete":
        with pytest.raises(ValueError, match="points3D.bin"):
            tool.refine_sparse_model("colmap", source, target)
    else:
        tool.refine_sparse_model("colmap", source, target)
        assert (target / "points3D.bin").read_bytes() == b"points"
        with pytest.raises(FileExistsError):
            tool.refine_sparse_model("colmap", source, target)
    assert target.exists() == (failure is None)
    assert source_file.read_text() == SIMPLE_RADIAL
    assert steps == ["model_converter", "bundle_adjuster"]
