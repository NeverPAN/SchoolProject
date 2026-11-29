"""Check the local Mock stack from a real browser, including transient UI failures."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from urllib.parse import urlsplit

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright


def local_photos(directory: Path) -> list[Path]:
    paths = []
    for i in range(4):
        image = Image.new("RGB", (320, 240) if i == 3 else (800, 600), "#c2d1ad")
        draw = ImageDraw.Draw(image)
        for y in range(0, image.height, 32):
            for x in range(0, image.width, 32):
                if (x // 32 + y // 32) % 2 == 0:
                    draw.rectangle((x, y, x + 30, y + 30), fill="#244638")
        draw.polygon([(30 + i * 14, 120), (176, 31 + i * 6), (241, 181)], fill="#dc7b45")
        file = directory / f"view-{i + 1}.jpg"
        image.save(file)
        paths.append(file)
    corrupt = directory / "bad-photo.jpg"
    corrupt.write_bytes(b"not an image")
    return [*paths, corrupt]


def run(base: str, shots: Path) -> None:
    username = f"mock_{uuid4().hex[:10]}"
    password = "local-browser-test-pass"
    project_name = "多视角重建 · 本地验收"
    with TemporaryDirectory(prefix="schoolproject-photos-") as images, sync_playwright() as p:
        files = local_photos(Path(images))
        browser = p.chromium.launch(args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])
        page = browser.new_page(viewport={"width": 1440, "height": 960}, accept_downloads=True)
        uncaught = []
        page.on("pageerror", lambda error: uncaught.append(str(error)))
        page.goto(base)
        expect(page.get_by_role("heading", name="进入工作台")).to_be_visible()
        page.screenshot(path=shots / "01-login.png")
        page.get_by_role("tab", name="注册").click()
        page.get_by_test_id("register-username").fill(username)
        page.get_by_test_id("register-password").fill(password)
        page.get_by_test_id("register-submit").click()
        expect(page.get_by_text("注册成功，请登录")).to_be_visible()
        page.get_by_test_id("login-password").fill(password)
        page.get_by_test_id("login-password").press("Enter")
        expect(page.get_by_role("heading", name="我的项目")).to_be_visible()
        expect(page.get_by_text("模拟模式", exact=True)).to_be_visible()
        page.get_by_role("button", name="新建项目").click()
        page.get_by_test_id("new-project-name").fill(project_name)
        page.get_by_test_id("create-project-btn").click()
        project = page.get_by_role("link", name=project_name)
        expect(project).to_be_visible()
        expect(page.locator(".el-message")).to_have_count(0)
        page.screenshot(path=shots / "02-projects.png")
        project.click()

        def fail_one_thumbnail(route):
            route.fulfill(status=503, json={"message": "临时读取失败"})

        page.route("**/api/v1/images/*/thumbnail", fail_one_thumbnail, times=1)
        page.locator('input[type="file"]').set_input_files(files)
        expect(page.get_by_test_id("upload-summary")).to_contain_text("成功 4 张 · 未成功 1 张", timeout=25000)
        expect(page.get_by_text("分辨率较低", exact=False)).to_be_visible()
        expect(page.get_by_role("button", name="重试 bad-photo.jpg")).to_be_visible()
        expect(page.locator(".upload-failures")).to_contain_text("请更换清晰且可打开的原文件")
        retry = page.get_by_role("button", name="重试缩略图")
        expect(retry).to_be_visible()
        retry.click()
        expect(retry).to_have_count(0)
        expect(page.locator(".thumb-box img")).to_have_count(4)
        page.wait_for_function("Array.from(document.querySelectorAll('.thumb-box img')).every(img => img.complete && img.naturalWidth > 0)")
        page.screenshot(path=shots / "03-photos.png")

        def fail_one_job_read(route):
            route.fulfill(status=503, json={"message": "临时读取失败"})

        page.route("**/api/v1/jobs/*", fail_one_job_read, times=1)
        page.get_by_role("button", name="创建重建任务").click()
        page.get_by_test_id("submit-job-btn").click()
        page.wait_for_url("**/jobs/*")
        expect(page.get_by_text("无法加载任务", exact=False)).to_be_visible()
        expect(page.get_by_test_id("job-status")).to_have_text("成功", timeout=90000)
        expect(page.get_by_text("模型已发布", exact=True)).to_be_visible()
        expect(page.get_by_test_id("job-stage-timeline")).to_contain_text("模型导出")
        expect(page.get_by_test_id("job-logs")).to_contain_text("mock")
        page.screenshot(path=shots / "04-job.png")
        expect(page.get_by_role("link", name="查看模型", exact=False)).to_be_visible()
        page.get_by_role("link", name="查看模型", exact=False).click()
        expect(page.get_by_label("三维模型画布")).to_be_visible(timeout=25000)
        expect(page.get_by_role("button", name="重置视角")).to_be_enabled()
        page.get_by_role("button", name="线框", exact=True).click()
        expect(page.get_by_role("button", name="线框", exact=True)).to_have_attribute("aria-pressed", "true")
        page.get_by_role("button", name="写实", exact=True).click()
        expect(page.get_by_role("button", name="写实", exact=True)).to_have_attribute("aria-pressed", "true")
        page.screenshot(path=shots / "05-viewer.png")

        model_id = page.url.rsplit("/", 1)[-1]
        token = page.evaluate("localStorage.getItem('recon_token')")
        source = page.request.get(f"{base}/api/v1/models/{model_id}/file", headers={"Authorization": f"Bearer {token}"})
        assert source.ok and source.body().startswith(b"glTF")
        with page.expect_download() as download:
            page.get_by_role("button", name="下载模型").click()
        result = download.value
        assert result.failure() is None
        assert result.suggested_filename.endswith(".glb")
        assert sha256(result.path().read_bytes()).digest() == sha256(source.body()).digest()

        page.get_by_role("link", name="返回项目成果", exact=False).click()
        expect(page.get_by_role("heading", name=project_name)).to_be_visible()
        expect(page.get_by_role("button", name="创建重建任务")).to_be_enabled()
        expect(page.locator(".el-message")).to_have_count(0)
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=shots / "06-mobile.png")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        page.get_by_role("button", name="创建重建任务").click()
        page.get_by_test_id("submit-job-btn").click()
        page.wait_for_url("**/jobs/*")
        page.get_by_role("button", name="取消任务").click()
        expect(page.get_by_test_id("job-status")).to_have_text("已取消", timeout=25000)
        page.get_by_role("button", name="断点恢复").click()
        expect(page.get_by_test_id("job-status")).to_have_text("成功", timeout=90000)
        assert not uncaught, [str(error) for error in uncaught]
        browser.close()
    print("PASS: registration, upload and quality, retry, live status, resume, WebGL, download, mobile")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:18086")
    parser.add_argument("--screenshots", type=Path, default=Path("data/local-mock/browser"))
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    if urlsplit(base).hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("This test only runs against an isolated local stack.")
    args.screenshots.mkdir(parents=True, exist_ok=True)
    run(base, args.screenshots)


if __name__ == "__main__":
    main()
