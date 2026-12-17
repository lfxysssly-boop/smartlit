"""Click the built SmartLit UI with a synthetic, same-contract API (no provider).

Run after serving web/dist on a loopback port:
  python -m pip install playwright
  python -m playwright install chromium
  python web/tests/local_workflow.py --url http://127.0.0.1:4173
Set PLAYWRIGHT_CHROMIUM_EXECUTABLE if using a local Chromium installation.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import os
import re
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Page, Route, expect, sync_playwright

PAPER = "/synthetic-ui/Paper Alpha.pdf"
MISSING = "/synthetic-ui/Missing.pdf"
FOLDER = "/synthetic-ui/Collection"
RECORDS = [
    {"file_id": "alpha", "title": "Synthetic Paper Alpha", "authors": ["Jia Chen"],
     "year": 2024, "category": "计算机视觉", "status": "completed"},
    {"file_id": "beta", "title": "Synthetic Paper Beta", "authors": ["Lin Wang"],
     "year": 2021, "category": "教育学", "status": "failed", "error_message": "PDF parsing failed"},
    *[
        {"file_id": f"paper-{n}", "title": f"Synthetic Iteration {n}", "authors": ["Testing Author"],
         "year": 2023, "category": "教育学", "status": "completed"}
        for n in range(20)
    ],
]
STATE = {"state": "idle", "current_file": None,
         "progress": {"total": 0, "completed": 0, "failed": 0, "pending": 0, "current_stage": "idle"}}


def fixture(page: Page, base: str, controls: bool = False, classification: bool = False) -> tuple[list[tuple[str, dict]], list[str]]:
    requests: list[tuple[str, dict]] = []
    external: list[str] = []
    records = deepcopy(RECORDS)
    if classification:
        records.append({"file_id": "final", "title": "Synthetic Second Page Record", "authors": [],
                        "year": 2024, "category": "教育学", "status": "completed"})
    status = deepcopy(STATE)
    active_import: Route | None = None
    first_stop = True
    first_rewrite = True
    rewritten = False

    def handle(route: Route) -> None:
        nonlocal active_import, first_stop, first_rewrite, rewritten
        u = urlsplit(route.request.url)
        if f"{u.scheme}://{u.netloc}" != base:
            external.append(route.request.url)
            route.abort()
            return
        if not u.path.startswith("/api/"):
            route.continue_()
            return
        q = {k: values[0] for k, values in parse_qs(u.query).items()}
        body = route.request.post_data_json if route.request.post_data else {}
        if route.request.method == "POST":
            requests.append((u.path, body))
        if u.path == "/api/health":
            route.fulfill(json={"status": "ok"})
        elif u.path == "/api/process":
            if body != {"file_path": PAPER}:
                route.fulfill(status=404, json={"success": False, "error": {"message": "找不到指定的 PDF"}})
                return
            route.fulfill(json={"status": "submitted", "stats": {
                "scanned": 1, "processed": 1, "failed": 0, "skipped_duplicates": 0}})
        elif u.path == "/api/import/scan":
            if body != {"scan_dir": FOLDER}:
                route.fulfill(status=400, json={"success": False, "error": {"message": "目录不符"}})
                return
            if controls:
                active_import = route
                status.update(state="running", current_file=PAPER)
                status["progress"].update(total=2, pending=2, current_stage="ai_extraction")
                return
            route.fulfill(json={"success": True, "data": {
                "scanned": 3, "processed": 1, "failed": 1, "skipped_duplicates": 1}})
        elif u.path == "/api/pipeline/status":
            route.fulfill(json={"success": True, "data": status})
            if status["state"] == "pausing":
                status.update(state="paused", current_file=None)
                status["progress"].update(completed=1, pending=1)
            elif status["state"] == "stopping":
                status.update(state="idle", current_file=None)
                status["progress"].update(completed=1, pending=1)
                if active_import:
                    active_import.fulfill(json={"success": True, "data": {
                        "scanned": 2, "processed": 1, "failed": 0, "skipped_duplicates": 0}})
                    active_import = None
        elif u.path == "/api/pipeline/pause":
            status["state"] = "pausing"
            route.fulfill(json={"success": True, "data": status})
        elif u.path == "/api/pipeline/resume":
            status["state"] = "running"
            route.fulfill(json={"success": True, "data": status})
        elif u.path == "/api/pipeline/stop":
            if first_stop:
                first_stop = False
                route.fulfill(status=409, json={"success": False, "error": {"message": "任务状态已更改"}})
                return
            status["state"] = "stopping"
            route.fulfill(json={"success": True, "data": status})
        elif u.path == "/api/pipeline/run" and q.get("resume") == "true":
            status["progress"].update(total=1, completed=1, pending=0)
            route.fulfill(json={"success": True, "data": {
                "scanned": 1, "processed": 1, "failed": 0, "skipped_duplicates": 0}})
        elif u.path.startswith("/api/records/") and u.path.endswith("/classify"):
            assert isinstance(body.get("category"), str) and body["category"].strip()
            file_id = u.path.split("/")[-2]
            record = next(item for item in records if item["file_id"] == file_id)
            if classification and file_id == "paper-5":
                route.fulfill(status=409, json={"success": False, "error": {"message": "模拟记录冲突"}})
                return
            record["category"] = body["category"]
            route.fulfill(json={"success": True, "data": {"file_id": file_id, "category": body["category"]}})
        elif u.path == "/api/records/alpha/sync":
            if first_rewrite:
                first_rewrite = False
                route.fulfill(status=409, json={"success": False, "error": {"message": "已有笔记暂不可用"}})
                return
            route.fulfill(json={"success": True, "data": {"file_id": "alpha", "synced": True, "changed": not rewritten}})
            rewritten = True
        elif u.path == "/api/logs":
            route.fulfill(json={"success": True, "data": {"logs": []}})
        elif u.path == "/api/rag/query":
            route.fulfill(json={"success": True, "data": {
                "mode": "generated" if body.get("generate") else "retrieval_only",
                "retrieval_mode": "lexical", "model": "fixture-local" if body.get("generate") else "none",
                "confidence": .49, "tokens_used": 0, "answer": "检索到了两条本地摘录。",
                "sources": [
                    {"id": "alpha-p2", "file_id": "alpha", "title": "Synthetic Paper Alpha",
                     "page": 2, "pages": 3, "kind": "page", "excerpt": "PDF 第二页的测试证据"},
                    {"id": "beta-metadata", "file_id": "beta", "title": "Synthetic Paper Beta",
                     "page": None, "pages": 0, "kind": "metadata", "excerpt": "图书元数据测试"},
                ],
            }})
        elif u.path == "/api/synthesis/generate":
            citation = {
                "index": 1, "title": "Synthetic Paper Alpha", "authors": "Jia Chen",
                "year": 2024, "file_id": "alpha",
                "evidence": [{"kind": "page", "page": 2, "excerpt": "合成综述证据。"}],
            }
            generated = body.get("type") == "literature_review"
            route.fulfill(json={"success": True, "data": {
                "title": "合成测试结果", "content": "Synthetic synthesis content [1]",
                "mode": "generated" if generated else "evidence_only",
                "citations": [citation], "model_used": "fixture-local" if generated else "none",
                "tokens_used": 25 if generated else 0, "verified": False,
                "citation_check": {"status": "valid" if generated else "not_run"},
            }})
        elif u.path == "/api/index/status":
            route.fulfill(json={"success": True, "data": {"enabled": False, "count": 0}})
        elif u.path == "/api/stats":
            categories = {r["category"]: sum(other["category"] == r["category"] for other in records) for r in records}
            route.fulfill(json={"success": True, "data": {"total_records": len(records), "categories": categories}})
        elif u.path == "/api/records":
            keyword = q.get("search", "").casefold()
            page_num, per_page = int(q.get("page", "1")), int(q.get("page_size", "20"))
            selected = [
                r for r in records
                if keyword in " ".join([r["title"], *r["authors"]]).casefold()
                and ("category" not in q or r["category"] == q["category"])
                and ("year" not in q or str(r["year"]) == q["year"])
                and ("status" not in q or r["status"] == q["status"])
            ]
            i = (page_num - 1) * per_page
            route.fulfill(json={"records": selected[i:i+per_page], "total": len(selected),
                                "page": page_num, "page_size": per_page})
        elif u.path.startswith("/api/export/"):
            suffix = {"bibtex": "bib", "ris": "ris", "csv": "csv"}.get(u.path.rsplit("/", 1)[1])
            if suffix:
                route.fulfill(status=200, headers={
                    "Content-Type": "application/octet-stream",
                    "Content-Disposition": f"attachment; filename=smartlit_export.{suffix}",
                }, body="Synthetic Paper Alpha\n")
            else:
                route.fulfill(status=400, json={"success": False})
        else:
            route.fulfill(status=404, json={"success": False, "error": {"message": "未模拟此接口"}})

    page.context.route("**/*", handle)
    page.context.route_web_socket("**/*", lambda ws: ws.send('{"type":"progress","active":false}'))
    return requests, external


def check_import(page: Page, requests: list[tuple[str, dict]]) -> None:
    expect(page.get_by_role("button", name="暂停分析")).to_be_disabled()
    expect(page.get_by_role("button", name="恢复分析")).to_be_disabled()
    expect(page.get_by_role("button", name="停止分析")).to_be_disabled()
    doc = page.get_by_label("单篇文件路径", exact=True)
    doc.fill(MISSING)
    page.get_by_role("button", name="处理该文件").click()
    expect(page.get_by_role("alert")).to_contain_text("找不到指定的 PDF")
    assert requests[-1] == ("/api/process", {"file_path": MISSING})
    doc.fill(PAPER)
    page.get_by_role("button", name="处理该文件").click()
    expect(page.get_by_role("status")).to_contain_text("扫描 1 份，完成 1 份，失败 0 份，重复跳过 0 份")
    assert requests[-1] == ("/api/process", {"file_path": PAPER})
    page.get_by_label("批量目录路径", exact=True).fill(FOLDER)
    page.get_by_role("button", name="扫描并处理目录").click()
    expect(page.get_by_role("status")).to_contain_text("扫描 3 份，完成 1 份，失败 1 份，重复跳过 1 份")
    assert requests[-1] == ("/api/import/scan", {"scan_dir": FOLDER})


def open_library(page: Page) -> None:
    page.get_by_role("button", name=re.compile(r"^我的书库")).click()
    expect(page.get_by_role("heading", name="我的学术书库")).to_be_visible()


def check_library(page: Page) -> None:
    open_library(page)
    page.get_by_role("button", name="Synthetic Paper Beta", exact=True).click()
    card = page.get_by_role("region", name="文献详情")
    expect(card.get_by_role("heading", name="Synthetic Paper Beta")).to_be_visible()
    expect(card).to_contain_text("Lin Wang")
    expect(card).to_contain_text("PDF parsing failed")
    expect(card.get_by_role("button", name="保存分类")).to_be_disabled()
    expect(card.get_by_role("button", name="同步分类到 Obsidian")).to_be_disabled()
    page.get_by_role("button", name="下一页").click()
    expect(page.get_by_role("button", name="Synthetic Iteration 19", exact=True)).to_be_visible()
    page.get_by_label("标题或作者", exact=True).fill("JIA")
    page.get_by_label("分类", exact=True).fill("计算机视觉")
    page.get_by_label("年份", exact=True).fill("2024")
    page.get_by_role("button", name="检索", exact=True).click()
    expect(page.get_by_role("button", name="Synthetic Paper Alpha", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Synthetic Paper Beta", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="下一页")).to_be_disabled()
    expect(card).to_contain_text("计算机视觉")
    page.get_by_label("标题或作者", exact=True).fill("no matches")
    page.get_by_role("button", name="检索", exact=True).click()
    expect(page.get_by_text("没有符合条件的文献")).to_be_visible()
    expect(card.get_by_role("heading", name="Synthetic Paper Alpha")).to_have_count(0)


def check_downloads(page: Page) -> None:
    open_library(page)
    for label, ext in (("BIB", "bib"), ("RIS", "ris"), ("CSV", "csv")):
        with page.expect_download() as downloaded:
            page.get_by_role("button", name=label, exact=True).click()
        file = downloaded.value
        assert file.suggested_filename == f"smartlit_export.{ext}"
        assert file.path().read_text(encoding="utf-8") == "Synthetic Paper Alpha\n"


def check_rag(page: Page, calls: list[tuple[str, dict]]) -> None:
    page.get_by_role("button", name=re.compile(r"^智库问答")).click()
    expect(page.get_by_text("尚未开始检索")).to_be_visible()
    assert not calls, "Opening the RAG tab should not automatically query"
    page.get_by_label("检索问题").fill("Synthetic PDF")
    page.get_by_role("button", name="检索文献证据").click()
    expect(page.get_by_text("仅检索证据", exact=True)).to_be_visible()
    expect(page.get_by_text("第 2 页 / 共 3 页")).to_be_visible()
    expect(page.get_by_text("无页码（仅元数据）")).to_be_visible()
    expect(page.get_by_text("置信度", exact=False)).to_have_count(0)
    assert calls[-1][0] == "/api/rag/query" and calls[-1][1]["generate"] is False
    page.get_by_label("由已配置模型生成回答").check()
    page.get_by_role("button", name="检索并生成回答").click()
    expect(page.get_by_text("模型生成回答", exact=True)).to_be_visible()
    assert calls[-1][0] == "/api/rag/query" and calls[-1][1]["generate"] is True


def check_controls(page: Page, calls: list[tuple[str, dict]]) -> None:
    panel = page.get_by_role("region", name="处理状态")
    pause = panel.get_by_role("button", name="暂停分析")
    resume = panel.get_by_role("button", name="恢复分析")
    stop = panel.get_by_role("button", name="停止分析")
    retry = panel.get_by_role("button", name="继续待处理")
    page.get_by_label("批量目录路径", exact=True).fill(FOLDER)
    page.get_by_role("button", name="扫描并处理目录").click()
    expect(page.get_by_role("status")).to_contain_text("等待后端返回")
    expect(pause).to_be_enabled()
    pause.click()
    expect(panel).to_contain_text("正在暂停")
    expect(panel).to_contain_text("已暂停", timeout=8000)
    expect(pause).to_be_disabled()
    resume.click()
    expect(panel).to_contain_text("处理中")
    stop.click()
    expect(page.get_by_role("alert")).to_contain_text("任务状态已更改")
    expect(stop).to_be_enabled()
    stop.click()
    expect(panel).to_contain_text("正在停止")
    expect(retry).to_be_enabled(timeout=8000)
    retry.click()
    expect(page.get_by_role("status")).to_contain_text("扫描 1 份，完成 1 份，失败 0 份")
    assert [path for path, _ in calls] == [
        "/api/import/scan", "/api/pipeline/pause", "/api/pipeline/resume",
        "/api/pipeline/stop", "/api/pipeline/stop", "/api/pipeline/run",
    ]


def check_record_actions(page: Page, calls: list[tuple[str, dict]]) -> None:
    open_library(page)
    page.get_by_role("button", name="Synthetic Paper Alpha", exact=True).click()
    card = page.get_by_role("region", name="文献详情")
    category = card.get_by_label("分类名称")
    category.fill("   ")
    expect(card.get_by_role("button", name="保存分类")).to_be_disabled()
    category.fill("  实验分类  ")
    card.get_by_role("button", name="保存分类").click()
    expect(card.get_by_role("status")).to_contain_text("分类已更新")
    expect(page.get_by_role("row").filter(has_text="Synthetic Paper Alpha")).to_contain_text("实验分类")

    rewrite = card.get_by_role("button", name="同步分类到 Obsidian")
    rewrite.click()
    expect(card.get_by_text("保留正文", exact=False)).to_be_visible()
    card.get_by_role("button", name="取消同步").click()
    assert calls == [("/api/records/alpha/classify", {"category": "实验分类"})]
    rewrite.click()
    card.get_by_role("button", name="确认同步").click()
    expect(card.get_by_role("alert")).to_contain_text("已有笔记暂不可用")
    expect(card.get_by_role("status")).to_have_count(0)
    rewrite.click()
    card.get_by_role("button", name="确认同步").click()
    expect(card.get_by_role("status")).to_contain_text("本地 Obsidian 笔记中的分类已更新")
    rewrite.click()
    card.get_by_role("button", name="确认同步").click()
    expect(card.get_by_role("status")).to_contain_text("本地笔记分类已是最新")
    assert [path for path, _ in calls] == ["/api/records/alpha/classify", *(["/api/records/alpha/sync"] * 3)]


def check_synthesis(page: Page, calls: list[tuple[str, dict]]) -> None:
    page.get_by_role("button", name=re.compile(r"^知识合成")).click()
    button = page.get_by_role("button", name="开始整理综述")
    expect(button).to_be_disabled()
    assert not calls, "No request should be sent before an explicit choice"
    page.get_by_role("checkbox", name=re.compile("Synthetic Paper Alpha")).check()
    expect(page.get_by_role("checkbox", name=re.compile("Synthetic Paper Beta"))).to_have_count(0)
    button.click()
    expect(page.get_by_text("仅整理文献证据，未生成综述")).to_be_visible()
    expect(page.get_by_text("第 2 页", exact=True)).to_be_visible()
    assert calls[-1][0] == "/api/synthesis/generate" and calls[-1][1]["file_ids"] == ["alpha"]
    assert calls[-1][1]["length"] == "standard"

    page.get_by_label("综述类型").select_option("literature_review")
    button.click()
    expect(page.get_by_text("模型生成综述", exact=True)).to_be_visible()
    expect(page.get_by_text("引用编号有效；未验证论述是否准确")).to_be_visible()
    expect(page.get_by_text("100%可靠", exact=False)).to_have_count(0)
    with page.expect_download() as started:
        page.get_by_role("button", name="下载 Markdown").click()
    downloaded = started.value
    assert downloaded.suggested_filename == "smartlit-synthesis.md"
    data = downloaded.path().read_text(encoding="utf-8")
    assert "Synthetic synthesis content [1]" in data and "Synthetic Paper Alpha" in data


def check_classification(page: Page, calls: list[tuple[str, dict]]) -> None:
    page.get_by_role("button", name=re.compile(r"^分类管理")).click()
    preview = page.get_by_role("button", name="预览改类")
    expect(preview).to_be_disabled()
    page.get_by_label("来源分类").select_option("教育学")
    page.get_by_label("目标分类").fill("合成目标类别")
    preview.click()
    expect(page.get_by_text("预计改类 21 篇", exact=False)).to_be_visible()
    assert not calls, "Preview must not write anything"
    page.get_by_role("button", name="取消批量改类").click()
    assert not calls, "Cancelling must not write anything"
    preview.click()
    page.get_by_role("button", name="确认批量改类").click()
    expect(page.get_by_role("status")).to_contain_text("成功 20 篇，失败 1 篇，跳过 0 篇", timeout=15000)
    expect(page.get_by_text("模拟记录冲突", exact=False)).to_be_visible()
    assert len(calls) == 21 and calls[-1] == ("/api/records/final/classify", {"category": "合成目标类别"})
    assert all(path != "/api/records/beta/classify" for path, _ in calls)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:4173")
    args = parser.parse_args()
    origin = args.url.rstrip("/")
    assert urlsplit(origin).hostname in {"127.0.0.1", "localhost", "::1"}, "Only test loopback"
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
            headless=True, args=["--disable-background-networking", "--no-first-run"])
        for name in ("imports", "library", "downloads", "rag", "offline", "controls", "record-actions", "synthesis", "classification"):
            context = browser.new_context(accept_downloads=True, viewport={"width": 1400, "height": 900})
            page = context.new_page()
            page.set_default_timeout(3500)
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            calls, external = fixture(page, origin, controls=name == "controls", classification=name == "classification")
            try:
                page.goto(origin)
                expect(page.get_by_role("heading", name="文献处理流水线")).to_be_visible()
                if name == "imports":
                    check_import(page, calls)
                elif name == "library":
                    check_library(page)
                elif name == "downloads":
                    check_downloads(page)
                elif name == "rag":
                    check_rag(page, calls)
                elif name == "controls":
                    check_controls(page, calls)
                elif name == "record-actions":
                    check_record_actions(page, calls)
                elif name == "synthesis":
                    check_synthesis(page, calls)
                elif name == "classification":
                    check_classification(page, calls)
                else:
                    assert not external, f"Browser tried reaching {external}"
                assert not errors, errors
            except Exception as exc:
                failures.append(name)
                print(f"FAIL {name}: {str(exc)[:1400]}", file=sys.stderr)
            else:
                print(f"PASS {name}")
            finally:
                context.close()
        browser.close()
    print(f"browser checks: {9 - len(failures)}/9")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
