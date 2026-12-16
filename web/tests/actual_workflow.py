"""Real browser → local FastAPI → PDF/SQLite/Obsidian → browser download.

Build web/dist first. The backend interpreter needs SmartLit installed; the
driver needs Python Playwright and Chromium. This test uses a fresh temporary
workspace, fabricated PDFs, and a deterministic AI-extraction replacement.
Nothing contacts a model or cloud document provider.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener

WEB = Path(__file__).resolve().parents[1]
ALPHA = "Synthetic Browser Paper Alpha"
BETA = "Synthetic Browser Paper Beta"
KEYWORD = "pyroglyph"
PAPERS = {"Alpha.pdf": (ALPHA, "Jia Chen", 2024, KEYWORD),
          "Beta.pdf": (BETA, "Lin Wang", 2025, "novacobalt")}


CONTROL_PAPERS = {
    "Cedar.pdf": ("Synthetic Control Cedar", "Fixture Author", 2024, "cedarsem"),
    "Elm.pdf": ("Synthetic Control Elm", "Fixture Author", 2024, "elmsem"),
    "Pine.pdf": ("Synthetic Control Pine", "Fixture Author", 2024, "pinesem"),
}


def wait_for(path: Path, seconds: float = 35) -> None:
    timeout = time.monotonic() + seconds
    while not path.is_file():
        if time.monotonic() >= timeout:
            raise TimeoutError("No synthetic test signal: " + path.name)
        time.sleep(0.025)


def start_backend(repository: Path, data: Path, rag: bool, controls: bool) -> None:
    sys.path.insert(0, str(repository))
    os.chdir(data)

    def local_network_only(event, args):
        if event == "socket.getaddrinfo" and args[0] not in (None, "127.0.0.1", "::1", "localhost"):
            raise RuntimeError("External DNS is disabled for this acceptance test")
        if event == "socket.connect" and isinstance(args[1], tuple) and args[1][0] not in ("127.0.0.1", "::1"):
            raise RuntimeError("External connections are disabled for this acceptance test")

    sys.addaudithook(local_network_only)
    import pymupdf
    import uvicorn
    from prompts.extraction_schemas import ExtractedKnowledge
    from smartlit.api import create_app
    from smartlit.config import SmartLitConfig
    from smartlit.pipeline import Pipeline

    folder = data / "papers"
    def write_papers(destination: Path, papers: dict) -> None:
        destination.mkdir()
        for filename, (title, author, _, marker) in papers.items():
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((72, 72), title + " by " + author + "\nSynthetic introduction with no external data.")
                pdf.new_page().insert_text((72, 72), "Physical page two contains the distinctive word " + marker + ".\n"
                                         "This text exists only to verify real local PDF parsing and page citations.")
                pdf.save(destination / filename)

    write_papers(folder, PAPERS)
    if controls:
        write_papers(data / "control-papers", CONTROL_PAPERS)

    config = SmartLitConfig()
    config.scan.scan_dir = str(folder)
    config.obsidian.vault_path = str(data / "vault")
    config.database.path = str(data / "test.db")
    config.report.output_dir = str(data / "reports")
    config.mineru.backend = "markitdown"
    config.mineru.allow_cloud_upload = False
    config.mineru.auto_fallback = False
    config.vector_store.enabled = rag
    config.vector_store.path = str(data / 'vectors')
    config.classifier.use_llm = False
    if controls:
        config.ai.max_concurrent = 1
    pipeline = Pipeline(config=config, output_dir=str(data / "parsed"))

    control_count = 0

    def fake_extract(*, content, file_path, **kwargs):
        nonlocal control_count
        name = Path(file_path).name
        if name in CONTROL_PAPERS:
            control_count += 1
            if control_count <= 2:
                (data / f"control-started-{control_count}").touch()
                wait_for(data / f"control-release-{control_count}")
        title, author, year, marker = (PAPERS | CONTROL_PAPERS)[name]
        assert marker in content, "The real local parser must extract the actual PDF text"
        return ExtractedKnowledge(title=title, authors=[author], year=year, abstract_zh="Synthetic local note")

    pipeline.ai_engine.extract = fake_extract
    app = create_app(config=config, pipeline=pipeline)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        (data / "port.txt").write_text(str(listener.getsockname()[1]), encoding="ascii")
        try:
            uvicorn.Server(uvicorn.Config(app, access_log=False)).run(sockets=[listener])
        finally:
            pipeline.db.close()


def check_browser(origin: str, data: Path, rag: bool, controls: bool, record_actions: bool, synthesis: bool) -> None:
    import re
    from playwright.sync_api import expect, sync_playwright

    external: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
            headless=True, args=["--disable-background-networking", "--no-first-run"],
        )
        context = browser.new_context(accept_downloads=True, viewport={"width": 1400, "height": 900})

        def local_only(route):
            if route.request.url.startswith(origin + "/"):
                route.continue_()
            else:
                external.append(route.request.url)
                route.abort()

        context.route("**/*", local_only)
        page = context.new_page()
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(origin)
        single = page.get_by_label("单篇文件路径", exact=True)
        single.fill(str(data / "papers" / "Absent.pdf"))
        page.get_by_role("button", name="处理该文件").click()
        expect(page.get_by_role("alert")).to_contain_text("Document file not found")
        print("PASS browser handles real FastAPI 404 for a missing synthetic file", flush=True)

        single.fill(str(data / "papers" / "Alpha.pdf"))
        page.get_by_role("button", name="处理该文件").click()
        expect(page.get_by_role("status")).to_contain_text("扫描 1 份，完成 1 份，失败 0 份，重复跳过 0 份", timeout=30000)
        expect(page.get_by_role("region", name="处理状态")).to_contain_text("已完成 1 / 1")
        open_library = page.get_by_role("button", name=re.compile(r"^我的书库"))
        open_library.click()
        page.get_by_role("button", name=ALPHA, exact=True).click()
        expect(page.get_by_role("region", name="文献详情")).to_contain_text("Jia Chen")
        expect(page.get_by_role("button", name=BETA, exact=True)).to_have_count(0)
        assert len(list((data / "vault").rglob("*.md"))) == 1
        print("PASS selected file only → actual PDF parse → SQLite record → Obsidian note → browser detail", flush=True)

        page.get_by_role("button", name=re.compile(r"^文献处理")).click()
        page.get_by_label("批量目录路径", exact=True).fill(str(data / "papers"))
        page.get_by_role("button", name="扫描并处理目录").click()
        expect(page.get_by_role("status")).to_contain_text("扫描 2 份，完成 1 份，失败 0 份，重复跳过 1 份", timeout=30000)
        assert len(list((data / "vault").rglob("*.md"))) == 2
        print("PASS real batch directory, one new record and one duplicate skipped", flush=True)

        open_library.click()
        page.get_by_label("标题或作者", exact=True).fill("lin wang")
        page.get_by_label("年份", exact=True).fill("2025")
        page.get_by_role("button", name="检索", exact=True).click()
        page.get_by_role("button", name=BETA, exact=True).click()
        expect(page.get_by_role("button", name=ALPHA, exact=True)).to_have_count(0)
        expect(page.get_by_role("region", name="文献详情")).to_contain_text("2025")
        with page.expect_download() as pending:
            page.get_by_role("button", name="BIB", exact=True).click()
        download = pending.value
        assert download.suggested_filename == "smartlit_export.bib"
        text = download.path().read_text(encoding="utf-8")
        assert ALPHA in text and BETA in text and "@article" in text
        print("PASS server-side title/author/year filter and real BibTeX download contains both persisted records", flush=True)

        if rag:
            page.get_by_role("button", name=re.compile(r"^智库问答")).click()
            expect(page.get_by_text("尚未开始检索", exact=True)).to_be_visible()
            page.get_by_label("检索问题").fill(KEYWORD)
            page.get_by_role("button", name="检索文献证据").click()
            expect(page.get_by_text("仅检索证据", exact=True)).to_be_visible()
            expect(page.get_by_text("第 2 页 / 共 2 页", exact=True)).to_be_visible()
            expect(page.get_by_role("region", name="文献证据")).to_contain_text(KEYWORD)
            print("PASS real local browser retrieval returns the synthetic quote and its physical PDF page", flush=True)

        if synthesis:
            page.get_by_role("button", name=re.compile(r"^知识合成")).click()
            button = page.get_by_role("button", name="开始整理综述")
            expect(button).to_be_disabled()
            page.get_by_role("checkbox", name=ALPHA, exact=True).check()
            button.click()
            expect(page.get_by_text("仅整理文献证据，未生成综述", exact=True)).to_be_visible()
            citations = page.get_by_role("region", name="综述来源")
            expect(citations).to_contain_text(ALPHA)
            expect(citations.get_by_text("第 2 页", exact=True)).to_be_visible()
            assert citations.get_by_text(BETA, exact=False).count() == 0
            with page.expect_download() as started:
                page.get_by_role("button", name="下载 Markdown").click()
            document = started.value.path().read_text(encoding="utf-8")
            assert "未生成综述" in document and KEYWORD in document
            print("PASS real evidence-only synthesis cites the chosen PDF and downloads actual Markdown", flush=True)

        if record_actions:
            open_library.click()
            page.get_by_role("button", name=BETA, exact=True).click()
            detail = page.get_by_role("region", name="文献详情")
            category = "Browser fixture category"
            detail.get_by_label("分类名称").fill(category)
            detail.get_by_role("button", name="保存分类").click()
            expect(detail.get_by_role("status")).to_contain_text("分类已更新")
            expect(detail).to_contain_text(category)

            # Re-enter the library and query the database, not the old React state.
            page.get_by_role("button", name=re.compile(r"^文献处理")).click()
            open_library.click()
            page.get_by_label("分类", exact=True).fill(category)
            page.get_by_role("button", name="检索", exact=True).click()
            page.get_by_role("button", name=BETA, exact=True).click()
            expect(page.get_by_role("button", name=ALPHA, exact=True)).to_have_count(0)
            expect(detail).to_contain_text(category)

            original = next(note for note in (data / "vault").rglob("*.md")
                            if BETA in note.read_text(encoding="utf-8"))
            before = original.read_text(encoding="utf-8") + "\nSynthetic manual edit.\n"
            original.write_text(before, encoding="utf-8")
            detail.get_by_role("button", name="同步分类到 Obsidian").click()
            detail.get_by_role("button", name="取消同步").click()
            assert original.read_text(encoding="utf-8") == before
            detail.get_by_role("button", name="同步分类到 Obsidian").click()
            detail.get_by_role("button", name="确认同步").click()
            expect(detail.get_by_role("status")).to_contain_text("本地 Obsidian 笔记中的分类已更新")
            after = original.read_text(encoding="utf-8")
            assert after != before and BETA in after and category in after
            assert "Synthetic manual edit." in after
            detail.get_by_role("button", name="同步分类到 Obsidian").click()
            detail.get_by_role("button", name="确认同步").click()
            expect(detail.get_by_role("status")).to_contain_text("本地笔记分类已是最新")
            assert original.read_text(encoding="utf-8") == after
            assert len(list((data / "vault").rglob("*.md"))) == 2
            print("PASS manual category persists; cancel preserves note; confirmed sync updates only the category in the original note", flush=True)

            page.get_by_role("button", name=re.compile(r"^分类管理")).click()
            page.get_by_label("来源分类").select_option(category)
            bulk_category = "Bulk browser category"
            page.get_by_label("目标分类").fill(bulk_category)
            page.get_by_role("button", name="预览改类").click()
            expect(page.get_by_text("预计改类 1 篇", exact=False)).to_be_visible()
            page.get_by_role("button", name="确认批量改类").click()
            expect(page.get_by_role("status")).to_contain_text("成功 1 篇，失败 0 篇，跳过 0 篇")
            open_library.click()
            page.get_by_label("分类", exact=True).fill(bulk_category)
            page.get_by_role("button", name="检索", exact=True).click()
            page.get_by_role("button", name=BETA, exact=True).click()
            expect(detail).to_contain_text(bulk_category)
            expect(page.get_by_role("button", name=ALPHA, exact=True)).to_have_count(0)
            assert original.read_text(encoding="utf-8") == after
            print("PASS confirmed batch move persists only the chosen category and leaves the note unchanged", flush=True)


        if controls:
            page.get_by_role("button", name=re.compile(r"^文献处理")).click()
            page.get_by_label("批量目录路径", exact=True).fill(str(data / "control-papers"))
            page.get_by_role("button", name="扫描并处理目录").click()
            monitor = page.get_by_role("region", name="处理状态")
            wait_for(data / "control-started-1")
            monitor.get_by_role("button", name="暂停分析").click()
            expect(monitor).to_contain_text("正在暂停")
            (data / "control-release-1").touch()
            expect(monitor).to_contain_text("已暂停", timeout=15000)
            expect(monitor).to_contain_text("已完成 1 / 3")
            assert not (data / "control-started-2").exists()
            monitor.get_by_role("button", name="恢复分析").click()
            wait_for(data / "control-started-2")
            monitor.get_by_role("button", name="停止分析").click()
            expect(monitor).to_contain_text("正在停止")
            (data / "control-release-2").touch()
            expect(page.get_by_role("status")).to_contain_text("扫描 3 份，完成 2 份，失败 0 份", timeout=15000)
            assert len(list((data / "vault").rglob("*.md"))) == 4
            monitor.get_by_role("button", name="继续待处理").click()
            expect(page.get_by_role("status")).to_contain_text("扫描 1 份，完成 1 份，失败 0 份", timeout=15000)
            expect(monitor).to_contain_text("已完成 1 / 1")
            assert len(list((data / "vault").rglob("*.md"))) == 5
            print("PASS browser pauses between PDFs, resumes, stops safely, and continues only the pending file", flush=True)

        assert not external, external
        assert not errors, errors
        print("PASS no external browser requests or page errors", flush=True)
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-repo", type=Path, default=WEB.parent)
    parser.add_argument("--backend-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--rag", action="store_true", help="Include real page-grounded local retrieval")
    parser.add_argument("--controls", action="store_true", help="Exercise real pipeline control at document boundaries")
    parser.add_argument("--record-actions", action="store_true", help="Verify real manual classification and Obsidian rewrite")
    parser.add_argument("--synthesis", action="store_true", help="Verify real evidence-only synthesis and download")
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    repository = args.backend_repo.resolve()
    if args.serve:
        start_backend(repository, args.serve.resolve(), args.rag, args.controls)
        return

    with tempfile.TemporaryDirectory(prefix="smartlit-browser-") as directory:
        folder = Path(directory)
        shutil.copytree(WEB / "dist", folder / "web" / "dist")
        # Start the backend without any application/provider environment secrets.
        env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "WINDIR", "LANG", "LC_ALL")
               if key in os.environ}
        env.update(HOME=directory, USERPROFILE=directory, TEMP=directory, TMP=directory,
                   LITELLM_LOCAL_MODEL_COST_MAP="True", ANONYMIZED_TELEMETRY="False", HF_HUB_OFFLINE="1")
        backend = subprocess.Popen(
            [os.path.abspath(args.backend_python), "-B", str(Path(__file__).resolve()), "--backend-repo",
             str(repository), "--serve", directory] +
            (["--rag"] if args.rag else []) + (["--controls"] if args.controls else []), env=env,
        )
        try:
            deadline = time.monotonic() + 35
            port_file = folder / "port.txt"
            get = build_opener(ProxyHandler({})).open
            while time.monotonic() < deadline:
                if backend.poll() is not None:
                    raise RuntimeError("Local backend exited before serving")
                if port_file.is_file():
                    origin = "http://127.0.0.1:" + port_file.read_text(encoding="ascii").strip()
                    try:
                        with get(origin + "/api/health", timeout=.5) as resp:
                            if resp.status == 200:
                                break
                    except OSError:
                        pass
                time.sleep(.1)
            else:
                raise RuntimeError("Local backend did not start within 35 seconds")
            check_browser(origin, folder, args.rag, args.controls, args.record_actions, args.synthesis)
        finally:
            # Release test barriers even after an assertion fails so the worker can exit cleanly.
            if args.controls:
                for n in (1, 2):
                    (folder / f"control-release-{n}").touch()
            backend.terminate()
            try:
                backend.wait(8)
            except subprocess.TimeoutExpired:
                backend.kill()
                backend.wait()


if __name__ == "__main__":
    main()
