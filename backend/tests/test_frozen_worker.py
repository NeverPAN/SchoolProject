"""Worker、恢复 API 与发布清单共用冻结配置和已验证的质量证据。"""
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import trimesh
from PIL import Image

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.entities import ReconstructionJob
from app.reconstruction import adapter, orientation, pipeline, profiles, texturer
from app.reconstruction.manifest import atomic_write_json, read_manifest, sha256_file
from app.services import image_service, job_service
from app.workers.jobs import run_reconstruction_job
from tests.test_mesh_quality import _camera_images_bin, _write_cloud


@pytest.fixture
def submitted(client, auth_headers, project, upload_images, monkeypatch, tmp_path, request):
    main, texture, other = (tmp_path / name for name in ("main.exe", "texture.exe", "worker.exe"))
    for binary in (main, texture, other):
        binary.write_text(binary.name)
        binary.chmod(binary.stat().st_mode | 0o111)
    split = getattr(request, "param", None) == "split"
    if split:
        monkeypatch.setattr(profiles, "SPEED_SPLIT_PATCHMATCH_ENGINE_SHA256", sha256_file(main))
    settings = get_settings()
    for key, value in {"recon_mode": "colmap", "colmap_bin": str(main), "colmap_texturer_bin": str(texture),
                       "colmap_gpu_index": "0,1", "recon_use_gpu": "1"}.items():
        monkeypatch.setattr(settings, key, value)
    probes = []

    def version(path):
        probes.append(path)
        return "COLMAP 3.13.0"

    monkeypatch.setattr(adapter, "get_colmap_version", version)
    monkeypatch.setattr(adapter, "colmap_has_cuda", lambda binary: binary == str(main))
    monkeypatch.setattr(profiles, "_visible_gpu_count", lambda: 2)
    monkeypatch.setattr(job_service, "enqueue_job", lambda *_: None)
    upload_images(3)
    preset = "speed_preview" if split else "speed"
    response = client.post(f"/api/v1/projects/{project['id']}/jobs", json={"preset": preset}, headers=auth_headers)
    assert response.status_code == 202, response.text
    job = response.json()
    monkeypatch.setattr(settings, "colmap_bin", str(other))
    monkeypatch.setattr(settings, "colmap_texturer_bin", str(other))
    monkeypatch.setattr(settings, "colmap_gpu_index", "7")
    monkeypatch.setattr(settings, "recon_use_gpu", "0")
    with SessionLocal() as db:
        row = db.get(ReconstructionJob, job["id"])
        checkpoint_dir = image_service.project_job_dir(row.project, row.id) / "checkpoints"
    return SimpleNamespace(job=job, main=main, texture=texture, probes=probes, checkpoints=checkpoint_dir)


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """替换原生进程，保留命令构造、检查点、质量分析和 Worker 发布。"""
    calls = []
    mesh = trimesh.creation.box(extents=[2, 2, 8])
    mesh.apply_translation([0, 0, 4])
    dense_cloud = tmp_path / "fused.ply"
    _write_cloud(dense_cloud, np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in range(9)]))
    image_name = "view.jpg"

    def run_command(self, args, *unused, **kwargs):
        calls.append([self.colmap_bin, *args])

        def path(flag):
            return Path(args[args.index(flag) + 1])

        command = args[0]
        if command == "feature_extractor":
            with closing(sqlite3.connect(path("--database_path"))) as db:
                db.execute("CREATE TABLE features(x)")
        elif command == "mapper":
            model = path("--output_path") / "0"
            model.mkdir()
            _camera_images_bin(model / "images.bin", [((1, 0, 0, 0), (0, 0, 0), image_name)])
            (model / "cameras.bin").write_bytes(b"fixture")
            (model / "points3D.bin").write_bytes(b"fixture")
        elif command == "image_undistorter":
            dense = path("--output_path")
            for name in ("sparse", "stereo", "images"):
                (dense / name).mkdir(parents=True)
            for name in pipeline.SPARSE_MODEL_FILES:
                (dense / "sparse" / name).write_bytes(b"fixture")
            for name in ("patch-match.cfg", "fusion.cfg"):
                (dense / "stereo" / name).write_text(f"{image_name}\n")
            (dense / "images" / image_name).write_bytes(b"fixture")
        elif command == "patch_match_stereo":
            kind = "geometric" if args[args.index("--PatchMatchStereo.geom_consistency") + 1] == "true" else "photometric"
            for name in ("depth_maps", "normal_maps"):
                (path("--workspace_path") / "stereo" / name / f"{image_name}.{kind}.bin").write_bytes(b"fixture")
        elif command == "stereo_fusion":
            path("--output_path").write_bytes(dense_cloud.read_bytes())
        elif command == "poisson_mesher":
            mesh.export(path("--output_path"))
        elif command == "mesh_texturer":
            directory = path("--output_path")
            mesh.export(directory / "mesh.ply")
            Image.new("RGB", (8, 8)).save(directory / "texture.png")
        return 0

    def probe_texturer(args, **kwargs):
        calls.append(args)
        options = ["--workspace_path", "--input_path", "--output_path", *texturer.TEXTURING_OPTIONS[::2]]
        return SimpleNamespace(returncode=0, stdout=" ".join(options))

    def photo_export(mesh_path, photo_path, output_path, up):
        output_path.write_bytes(mesh.export(file_type="glb"))
        return {}

    monkeypatch.setattr(adapter.ColmapAdapter, "run_command", run_command)
    monkeypatch.setattr(texturer.subprocess, "run", probe_texturer)
    monkeypatch.setattr(texturer, "estimate_upright", lambda *args: None)
    monkeypatch.setattr("app.reconstruction.photo_export.photo_mesh_to_glb", photo_export)
    monkeypatch.setattr(orientation, "estimate_display_up", lambda _: [0, 0, 1])
    monkeypatch.setattr(pipeline, "_export_sparse_to_ply", lambda *args: None)
    return calls


def _published_manifest(client, headers, project_id):
    models = client.get(f"/api/v1/projects/{project_id}/models", headers=headers).json()
    model = next(model for model in models if model["model_type"] == "web")
    response = client.get(f"/api/v1/models/{model['id']}/manifest", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["manifest"]


@pytest.mark.parametrize("interrupted_at", [None, "TEXTURING", "EXPORTING", "MISSING_DIAGNOSTIC"])
def test_frozen_worker_and_quality_publication(client, auth_headers, project, submitted, cli, monkeypatch, interrupted_at):
    job_id = submitted.job["id"]
    resolved = submitted.job["config"]["resolved"]
    assert resolved["colmap_bin"] == str(submitted.main) and resolved["colmap_bin_sha256"] == sha256_file(submitted.main)
    assert resolved["texturer_bin"] == str(submitted.texture) and resolved["texturer_bin_sha256"] == sha256_file(submitted.texture)

    original_export = pipeline.ColmapPipeline._stage_export
    original_texture = pipeline.ColmapPipeline._stage_texturing

    def stop_before_texture(*args, **kwargs):
        raise pipeline.StageCancelled("TEXTURING")

    def stop_after_export(*args, **kwargs):
        original_export(*args, **kwargs)
        raise pipeline.StageCancelled("EXPORTING")

    if interrupted_at == "EXPORTING":
        monkeypatch.setattr(pipeline.ColmapPipeline, "_stage_export", stop_after_export)
    elif interrupted_at:
        monkeypatch.setattr(pipeline.ColmapPipeline, "_stage_texturing", stop_before_texture)
    result = run_reconstruction_job(job_id)

    mesh_checkpoint = submitted.checkpoints / "MESHING"
    saved = read_manifest(mesh_checkpoint)
    expected_quality = saved["extra"]
    poisson_runs = len(expected_quality["mesh_candidates"])
    assert expected_quality["top_view_warning"].startswith("顶部视角不足")
    if interrupted_at:
        assert result == {"ok": True, "cancelled": True}
        if interrupted_at == "MISSING_DIAGNOSTIC":
            saved.pop("extra")
            atomic_write_json(mesh_checkpoint / "manifest.json", saved)
            expected_quality = {"diagnostic_error": "网格检查点缺少质量诊断，顶部结果不可判定"}
        monkeypatch.setattr(pipeline.ColmapPipeline, "_stage_texturing", original_texture)
        monkeypatch.setattr(pipeline.ColmapPipeline, "_stage_export", original_export)
        response = client.post(f"/api/v1/jobs/{job_id}/resume", headers=auth_headers)
        assert response.status_code == 200, response.text
        result = run_reconstruction_job(job_id)

    assert result["ok"], result
    manifest = _published_manifest(client, auth_headers, project["id"])
    assert manifest["mesh_quality"] == expected_quality
    if "top_view_warning" in expected_quality:
        assert result["warnings"].count(expected_quality["top_view_warning"]) == 1
    assert manifest["engine"]["gpu_index"] == manifest["resolved_params"]["gpu_index"] == "0,1"
    assert manifest["engine"]["binary_sha256"] == resolved["colmap_bin_sha256"]
    assert manifest["photo_texture"]["implementation"]["binary_sha256"] == resolved["texturer_bin_sha256"]
    dense_checkpoint = read_manifest(submitted.checkpoints / "DENSE_RECONSTRUCTION")
    assert dense_checkpoint["params"]["engine"] == manifest["engine"]
    assert dense_checkpoint["params"]["gpu_index"] == "0,1"
    assert "num_geometric_iterations" not in dense_checkpoint["params"]
    assert all(path == str(submitted.main) for path in submitted.probes)
    extract, = (cmd for cmd in cli if cmd[1] == "feature_extractor")
    assert extract[extract.index("--FeatureExtraction.use_gpu") + 1] == "1"
    dense, = (cmd for cmd in cli if cmd[1] == "patch_match_stereo")
    assert dense[0] == str(submitted.main) and dense[dense.index("--PatchMatchStereo.gpu_index") + 1] == "0,1"
    assert sum(cmd[1] == "poisson_mesher" for cmd in cli) == poisson_runs
    assert [cmd[0] for cmd in cli if cmd[1] == "mesh_texturer"] == [str(submitted.texture)] * 2


@pytest.mark.parametrize("submitted", ["split"], indirect=True)
@pytest.mark.parametrize("attempt", ["success", "missing_photometric", "cancel_geometry"])
def test_split_patchmatch_publishes_complete_checkpoint_only(client, auth_headers, project, submitted, cli,
                                                           monkeypatch, attempt):
    job_id = submitted.job["id"]
    assert submitted.job["config"]["resolved"]["patchmatch_geometric_iterations"] == 2
    dense_checkpoint = submitted.checkpoints / "DENSE_RECONSTRUCTION"
    real_stub = adapter.ColmapAdapter.run_command

    def interrupted(self, args, *rest, **kwargs):
        if args[0] != "patch_match_stereo":
            return real_stub(self, args, *rest, **kwargs)
        geometric = args[args.index("--PatchMatchStereo.geom_consistency") + 1] == "true"
        if geometric and attempt == "cancel_geometry":
            raise pipeline.StageCancelled("DENSE_RECONSTRUCTION")
        real_stub(self, args, *rest, **kwargs)
        if not geometric and attempt == "missing_photometric":
            dense = Path(args[args.index("--workspace_path") + 1])
            (dense / "stereo/normal_maps/view.jpg.photometric.bin").unlink()

    monkeypatch.setattr(adapter.ColmapAdapter, "run_command", interrupted)
    result = run_reconstruction_job(job_id)
    if attempt != "success":
        assert read_manifest(dense_checkpoint) is None
        assert [cmd[1] for cmd in cli].count("patch_match_stereo") == 1
        if attempt == "missing_photometric":
            assert not result["ok"] and result["stage"] == "DENSE_RECONSTRUCTION"
            return
        assert result == {"ok": True, "cancelled": True}
        monkeypatch.setattr(adapter.ColmapAdapter, "run_command", real_stub)
        response = client.post(f"/api/v1/jobs/{job_id}/resume", headers=auth_headers)
        assert response.status_code == 200, response.text
        result = run_reconstruction_job(job_id)

    assert result["ok"], result
    photo, geometry = [cmd for cmd in cli if cmd[1] == "patch_match_stereo"][-2:]
    assert photo[-2:] == ["--PatchMatchStereo.filter", "false"]
    assert photo[photo.index("--PatchMatchStereo.geom_consistency") + 1] == "false"
    assert photo[photo.index("--PatchMatchStereo.num_iterations") + 1] == "3"
    assert "--PatchMatchStereo.filter" not in geometry
    assert geometry[geometry.index("--PatchMatchStereo.geom_consistency") + 1] == "true"
    assert geometry[geometry.index("--PatchMatchStereo.num_iterations") + 1] == "2"
    checkpoint = read_manifest(dense_checkpoint)
    assert checkpoint["params"]["num_iterations"] == 3
    assert checkpoint["params"]["num_geometric_iterations"] == 2
    assert {Path(row["path"]).name for row in checkpoint["files"]} == {
        "view.jpg.photometric.bin", "view.jpg.geometric.bin",
    }
    assert len(checkpoint["files"]) == 4
    published = _published_manifest(client, auth_headers, project["id"])["resolved_params"]
    assert (published["patchmatch_iterations"], published["patchmatch_geometric_iterations"]) == (3, 2)


@pytest.mark.parametrize("problem,code", [("binary", "COLMAP_BINARY_MISMATCH"), ("gpu", "GPU_INDEX_UNAVAILABLE")])
def test_worker_rejects_changed_binary_or_unavailable_gpu(client, auth_headers, submitted, cli, monkeypatch, problem, code):
    if problem == "binary":
        submitted.main.write_bytes(b"replacement with identical configured path")
    else:
        monkeypatch.setattr(profiles, "_visible_gpu_count", lambda: 1)
    job_id = submitted.job["id"]
    result = run_reconstruction_job(job_id)
    assert not result["ok"] and result["stage"] == "IMAGE_VALIDATION"
    response = client.get(f"/api/v1/jobs/{job_id}", headers=auth_headers)
    assert response.json()["error_code"] == code
    assert not cli


def test_worker_falls_back_without_running_replaced_texturer(client, auth_headers, project, submitted, cli):
    submitted.texture.write_bytes(b"replacement texturer")
    result = run_reconstruction_job(submitted.job["id"])
    assert result["ok"]
    manifest = _published_manifest(client, auth_headers, project["id"])
    assert manifest["photo_texture"]["status"] == "fallback"
    assert "任务冻结的贴图工具不可用或已变更" in manifest["photo_texture"]["reason"]
    assert all(cmd[1] != "mesh_texturer" for cmd in cli)
