"""Click the built SmartLit UI with a synthetic, same-contract API (no provider).

Run after serving web/dist on a loopback port:
  python -m pip install playwright
  python -m playwright install chromium
  python web/tests/local_workflow.py --url http://127.0.0.1:4173
Set PLAYWRIGHT_CHROMIUM_EXECUTABLE if using a local Chromium installation.
"""
from __future__ import annotations

import argparse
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


def fixture(page: Page, base: str) -> tuple[list[tuple[str, dict]], list[str]]:
    requests: list[tuple[str, dict]] = []
    external: list[str] = []

    def handle(route: Route) -> None:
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
            route.fulfill(json={"success": True, "data": {
                "scanned": 3, "processed": 1, "failed": 1, "skipped_duplicates": 1}})
        elif u.path == "/api/pipeline/status":
            route.fulfill(json={"success": True, "data": STATE})
        elif u.path == "/api/logs":
            route.fulfill(json={"success": True, "data": {"logs": []}})
        elif u.path == "/api/rag/query":
            route.fulfill(json={"success": True, "data": {
                "mode": "retrieval_only", "retrieval_mode": "lexical", "model": "none",
                "confidence": .49, "tokens_used": 0, "answer": "检索到了两条本地摘录。",
                "sources": [
                    {"id": "alpha-p2", "file_id": "alpha", "title": "Synthetic Paper Alpha",
                     "page": 2, "pages": 3, "kind": "page", "excerpt": "PDF 第二页的测试证据"},
                    {"id": "beta-metadata", "file_id": "beta", "title": "Synthetic Paper Beta",
                     "page": None, "pages": 0, "kind": "metadata", "excerpt": "图书元数据测试"},
                ],
            }})
        elif u.path == "/api/index/status":
            route.fulfill(json={"success": True, "data": {"enabled": False, "count": 0}})
        elif u.path == "/api/stats":
            route.fulfill(json={"success": True, "data": {"total_records": len(RECORDS)}})
        elif u.path == "/api/records":
            keyword = q.get("search", "").casefold()
            page_num, per_page = int(q.get("page", "1")), int(q.get("page_size", "20"))
            selected = [
                r for r in RECORDS
                if keyword in " ".join([r["title"], *r["authors"]]).casefold()
                and ("category" not in q or r["category"] == q["category"])
                and ("year" not in q or str(r["year"]) == q["year"])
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
    expect(card.get_by_role("button", name="重分类")).to_be_disabled()
    expect(card.get_by_role("button", name="手动同步到 Obsidian")).to_be_disabled()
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
        for name in ("imports", "library", "downloads", "rag", "offline"):
            context = browser.new_context(accept_downloads=True, viewport={"width": 1400, "height": 900})
            page = context.new_page()
            page.set_default_timeout(3500)
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            calls, external = fixture(page, origin)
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
    print(f"browser checks: {5 - len(failures)}/5")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
