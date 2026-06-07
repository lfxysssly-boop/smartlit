"""SmartLit CLI — command-line interface for the academic literature processing system."""
from __future__ import annotations

import time

import typer
from rich.console import Console
from rich.table import Table
from pathlib import Path

from smartlit.config import load_config
from smartlit.pipeline import Pipeline
from smartlit.db import Database
from smartlit.utils.logger import setup_logger

app = typer.Typer(name="smartlit", help="SmartLit - 学术文献智能处理系统", add_completion=False)
console = Console()

# --- Phase 2.2: Import commands ---
import_app = typer.Typer(name="import", help="文献导入命令")


@import_app.command("file")
def import_file_cmd(
    file_path: str = typer.Argument(..., help="要导入的文件路径"),
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """导入单个文件 (RIS/BibTeX/XML/CSV)"""
    from smartlit.import_hub import ImportHub

    config = load_config(config_path)
    hub = ImportHub(config=config.import_hub)
    records = hub.import_single(Path(file_path))

    if not records:
        console.print("[yellow]未导入任何记录[/yellow]")
        return

    console.print(f"[green]成功导入 {len(records)} 条记录[/green]")
    table = Table(title="导入结果")
    table.add_column("Title", style="cyan", max_width=50)
    table.add_column("Authors", max_width=30)
    table.add_column("Year")
    table.add_column("Format")
    for rec in records[:20]:
        table.add_row(
            rec.title[:48] + ".." if len(rec.title) > 50 else rec.title,
            ", ".join(rec.authors[:2]) + ("..." if len(rec.authors) > 2 else ""),
            rec.year or "",
            rec.source_format,
        )
    if len(records) > 20:
        table.add_row(f"... +{len(records) - 20} more", "", "", "")
    console.print(table)


@import_app.command("dir")
def import_dir_cmd(
    scan_dir: str | None = typer.Argument(None, help="导入目录路径 (默认使用配置中的 import_dir)"),
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """扫描目录并批量导入"""
    from smartlit.import_hub import ImportHub

    config = load_config(config_path)
    hub = ImportHub(config=config.import_hub)
    target = Path(scan_dir) if scan_dir else None
    records = hub.scan_and_import(target)

    stats = hub.get_stats()
    table = Table(title="导入统计")
    table.add_column("指标", style="cyan")
    table.add_column("数量", style="green", justify="right")
    table.add_row("扫描文件数", str(stats.files_scanned))
    table.add_row("成功导入", str(stats.files_imported))
    table.add_row("失败", str(stats.files_failed))
    table.add_row("跳过(不支持)", str(stats.skipped_unsupported))
    table.add_row("总记录数", str(stats.records_imported))
    if stats.format_counts:
        for fmt, cnt in stats.format_counts.items():
            table.add_row(f"  {fmt}", str(cnt))
    console.print(table)


@import_app.command("guide")
def import_guide_cmd(
    name: str = typer.Argument(..., help="文献管理工具名称 (mendeley/endnote/wanfang/weipu/noteexpress/zotero)"),
):
    """显示文献管理工具的导出指南"""
    from smartlit.import_hub import ImportHub

    guide = ImportHub.get_guide(name)
    if guide is None:
        console.print(f"[red]未找到 '{name}' 的导出指南[/red]")
        available = ", ".join(ImportHub.list_guides())
        console.print(f"可用指南: {available}")
        return

    console.print(f"[bold green]{guide['name']} 导出指南[/bold green]")
    console.print()
    console.print(guide["steps"])
    console.print()
    if guide.get("note"):
        console.print(f"[yellow]提示: {guide['note']}[/yellow]")


@import_app.command("stats")
def import_stats_cmd(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """显示支持的导入格式和导入器信息"""
    from smartlit.importers import IMPORTERS

    table = Table(title="导入器信息")
    table.add_column("格式", style="cyan")
    table.add_column("扩展名")
    table.add_column("可用")

    for importer in IMPORTERS:
        exts = ", ".join(sorted(importer.SUPPORTED_EXTENSIONS))
        # Check if the importer's dependencies are available
        from smartlit import importers as imp_mod
        available = "Yes"
        if importer.format_name == "RIS" and not imp_mod.HAS_RISPY:
            available = "No (pip install rispy)"
        elif importer.format_name == "BibTeX" and not imp_mod.HAS_BIBTEXPARSER:
            available = "No (pip install bibtexparser)"
        table.add_row(importer.format_name, exts, available)

    console.print(table)



# --- Phase 4: Schedule commands ---
schedule_app = typer.Typer(name="schedule", help="定时扫描命令")


@schedule_app.command("start")
def schedule_start(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """启动定时扫描"""
    from smartlit.scheduler import ScanScheduler
    config = load_config(config_path)
    pipeline = Pipeline(config=config)
    scheduler = ScanScheduler(config=config.scheduler, scan_fn=pipeline.run)
    if scheduler.start():
        console.print("[green]定时扫描已启动[/green]")
        import time
        try:
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            scheduler.stop()
            console.print("[yellow]定时扫描已停止[/yellow]")
    else:
        console.print("[red]启动失败[/red]")


@schedule_app.command("status")
def schedule_status():
    """查看定时扫描状态"""
    console.print("[yellow]Scheduler status requires a running instance[/yellow]")


app.add_typer(schedule_app, name="schedule")


# --- Phase 4: Sync commands ---
sync_app = typer.Typer(name="sync", help="多知识库同步命令")


@sync_app.command("status")
def sync_status(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """查看同步状态"""
    config = load_config(config_path)
    from smartlit.sync import SyncManager
    manager = SyncManager(config)
    status = manager.get_status()
    table = Table(title="Sync Status")
    table.add_column("Target", style="cyan")
    table.add_column("Enabled")
    table.add_column("Details")
    for target, info in status.items():
        table.add_row(target, str(info.get("enabled", False)), str(info))
    console.print(table)


@sync_app.command("test")
def sync_test(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """测试同步连接"""
    config = load_config(config_path)
    from smartlit.sync import SyncManager
    manager = SyncManager(config)
    results = manager.test_connections()
    for target, result in results.items():
        status = "[green]OK[/green]" if result.get("ok") else "[red]FAILED[/red]"
        console.print(f"  {target}: {status} - {result}")
    if not results:
        console.print("[yellow]No sync targets configured[/yellow]")


app.add_typer(sync_app, name="sync")


# --- Phase 4: Classify command ---
@app.command()
def classify(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
    force: bool = typer.Option(False, "--force", "-f", help="重新分类已分类记录"),
):
    """对已处理记录重新分类"""
    from smartlit.classifier import DocumentClassifier
    config = load_config(config_path)
    db = Database(config.database.path)
    records = db.get_records_by_status(ProcessingStatus.COMPLETED)
    db.close()
    if not records:
        console.print("[yellow]没有已完成的记录[/yellow]")
        return
    classifier = DocumentClassifier(config=config.classifier)
    classified = 0
    for rec in records:
        if rec.category and not force:
            continue
        result = classifier.classify(
            title=rec.title, authors=rec.authors, year=rec.year,
            file_path=rec.original_path,
        )
        classified += 1
    console.print(f"[green]分类完成: {classified}/{len(records)} 条记录[/green]")


app.add_typer(import_app, name="import")



@app.command()
def run(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c", help="配置文件路径"),
    scan_dir: str | None = typer.Option(None, "--scan-dir", "-s", help="覆盖配置中的扫描目录"),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="只扫描不处理，预览待处理文件"),
    resume: bool = typer.Option(False, "--resume", "-r", help="断点续传：只处理未完成的记录"),
    retry_failed: bool = typer.Option(False, "--retry-failed", help="重试所有失败的记录"),
):
    """运行文献处理流水线"""
    config = load_config(config_path)
    if scan_dir:
        config.scan.scan_dir = scan_dir
    console.print("[bold green]SmartLit 开始运行[/bold green]")
    console.print(f"  扫描目录: {config.scan.scan_dir}")
    console.print(f"  AI模型: {config.ai.model}")
    console.print(f"  输出目录: {config.obsidian.vault_path}/{config.obsidian.output_folder}")

    if dry_run:
        from smartlit.scanner import DocumentScanner

        scanner = DocumentScanner(
            extensions=config.scan.file_extensions,
            ignore_patterns=config.scan.ignore_patterns,
        )
        files = scanner.scan(config.scan.scan_dir)
        console.print(f"\n[yellow]预览模式 — 发现 {len(files)} 个文件:[/yellow]")
        for f in files[:20]:
            console.print(f"    {f.name}")
        if len(files) > 20:
            console.print(f"  ... 还有 {len(files) - 20} 个文件")
        return

    pipeline = Pipeline(config=config)
    stats = pipeline.run(resume=resume, retry_failed=retry_failed)

    table = Table(title="处理统计")
    table.add_column("指标", style="cyan")
    table.add_column("数量", style="green", justify="right")
    table.add_row("扫描文件数", str(stats["scanned"]))
    table.add_row("新文件", str(stats["new_files"]))
    table.add_row("重复跳过", str(stats["skipped_duplicates"]))
    table.add_row("成功处理", str(stats["processed"]))
    table.add_row("失败", str(stats["failed"]))
    table.add_row("笔记生成", str(stats["notes_generated"]))
    if retry_failed:
        table.add_row("重试失败记录", str(stats.get("retried_failed", 0)))
    console.print(table)


@app.command()
def status(config_path: str = typer.Option("config.default.yaml", "--config", "-c")):
    """查看处理状态统计"""
    config = load_config(config_path)
    db = Database(config.database.path)
    console.print("[bold]文献处理状态[/bold]")
    pending = db.get_pending_records()
    console.print(f"  待处理: {len(pending)} 篇")
    db.close()


@app.command()
def init(output_path: str = typer.Option("config.yaml", "--output", "-o")):
    """生成默认配置文件"""
    import shutil

    default_config = Path(__file__).parent.parent / "config.default.yaml"
    if default_config.exists():
        shutil.copy(default_config, output_path)
        console.print(f"[green]配置文件已生成: {output_path}[/green]")
    else:
        console.print("[red]未找到默认配置模板[/red]")


@app.command()
def watch(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c", help="配置文件路径"),
    scan_dir: str | None = typer.Option(None, "--scan-dir", "-s", help="覆盖配置中的扫描目录"),
):
    """启动文件监控模式，自动处理新文件"""
    from smartlit.watcher import FileWatcher

    config = load_config(config_path)
    if scan_dir:
        config.scan.scan_dir = scan_dir
    config.scan.watch_mode = True

    pipeline = Pipeline(config=config)
    watcher = FileWatcher(config=config, pipeline=pipeline)

    console.print("[bold green]SmartLit 文件监控已启动[/bold green]")
    console.print(f"  监控目录: {config.scan.scan_dir}")
    console.print(f"  文件类型: {', '.join(config.scan.file_extensions)}")
    console.print("  按 Ctrl+C 停止监控")

    watcher.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        watcher.stop()
        console.print("[bold yellow]SmartLit 文件监控已停止[/bold yellow]")




@app.command()
def export(
    format: str = typer.Option("bibtex", "--format", "-f", help="Export format: bibtex, ris, csv, json"),
    output: str = typer.Option("refs.bib", "--output", "-o", help="Output file path"),
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Export processed records"""
    from smartlit.exporter import Exporter

    config = load_config(config_path)
    db = Database(config.database.path)
    exp = Exporter(db)

    fmt = format.lower()
    if fmt == "bibtex":
        count = exp.export_bibtex(output)
    elif fmt == "ris":
        count = exp.export_ris(output)
    elif fmt == "csv":
        count = exp.export_csv(output)
    elif fmt == "json":
        count = exp.export_json(output)
    else:
        console.print(f"[red]Unknown format: {format}[/red]")
        db.close()
        raise typer.Exit(1)

    db.close()
    console.print(f"[green]Exported {count} records to {output} ({format})[/green]")


@app.command()
def report(
    output: str = typer.Option("report.md", "--output", "-o", help="Report output path"),
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Generate processing report"""
    from smartlit.exporter import Exporter

    config = load_config(config_path)
    db = Database(config.database.path)
    exp = Exporter(db)
    content_text = exp.generate_report(output)
    db.close()
    console.print(f"[green]Report generated: {output}[/green]")


@app.command(name="prompts")
def prompts_list(
    template: str | None = typer.Option(None, "--template", "-t", help="Show specific template"),
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """List or show prompt templates"""
    from smartlit.prompt_manager import PromptManager

    config = load_config(config_path)
    pm = PromptManager(template_dir="prompts")

    if template:
        t = pm.get_template(template)
        console.print(f"[bold]Template: {template}[/bold]")
        console.print(f"System prompt:\n{t['system_prompt'][:200]}...")
        console.print(f"User template:\n{t['user_prompt_template'][:200]}...")
    else:
        templates = pm.list_templates()
        table = Table(title="Prompt Templates")
        table.add_column("Name", style="cyan")
        table.add_column("Description")
        for t in templates:
            table.add_row(t["name"], t["description"])
        console.print(table)


@app.command()
def check(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Environment health check"""
    import sys
    import shutil

    table = Table(title="Environment Check")
    table.add_column("Check", style="cyan")
    table.add_column("Status", style="green")
    table.add_column("Details")

    # Python version
    ver = sys.version.split()[0]
    table.add_row("Python Version", "OK" if sys.version_info >= (3, 11) else "WARN", ver)

    # Dependencies
    for mod in ["yaml", "pydantic", "rich", "typer"]:
        try:
            __import__(mod)
            table.add_row(f"Module {mod}", "OK", "")
        except ImportError:
            table.add_row(f"Module {mod}", "MISSING", f"pip install {mod}")

    for mod in ["litellm", "instructor", "watchdog", "fastapi", "jinja2"]:
        try:
            __import__(mod)
            table.add_row(f"Module {mod} (optional)", "OK", "")
        except ImportError:
            table.add_row(f"Module {mod} (optional)", "NOT INSTALLED", "")

    # Config file
    config = load_config(config_path)
    table.add_row("Config File", "OK", config_path)

    # Database
    try:
        db = Database(config.database.path)
        counts = db.get_status_counts()
        db.close()
        table.add_row("Database", "OK", f"Records: {sum(counts.values())}")
    except Exception as e:
        table.add_row("Database", "ERROR", str(e))

    console.print(table)


@app.command()
def stats(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Detailed processing statistics"""
    config = load_config(config_path)
    db = Database(config.database.path)
    counts = db.get_status_counts()
    db.close()

    table = Table(title="Processing Statistics")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green", justify="right")

    total = sum(counts.values())
    table.add_row("Total Records", str(total))
    for status_val in ["completed", "failed", "pending", "parsing", "extracting", "saving", "skipped"]:
        cnt = counts.get(status_val, 0)
        if cnt > 0:
            table.add_row(f"  {status_val}", str(cnt))

    # Cache stats if available
    try:
        from smartlit.cache import AICache
        cache = AICache(config.database.path.replace(".db", "_cache.db"))
        cache_stats = cache.stats()
        cache.close()
        table.add_row("Cache Entries", str(cache_stats["total_entries"]))
        table.add_row("Cache Size", f"{cache_stats['total_bytes'] / 1024:.1f} KB")
    except Exception:
        pass

    console.print(table)


@app.command()
def clean(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
    dry_run: bool = typer.Option(False, "--dry-run", "-n"),
):
    """Clean temporary files and expired cache"""
    config = load_config(config_path)
    cleaned = 0

    # Clean converted output dir
    for d in [config.converter.output_dir, config.cleaner.output_dir]:
        p = Path(d)
        if p.exists():
            for f in p.iterdir():
                if f.is_file():
                    if dry_run:
                        console.print(f"  [yellow]Would remove:[/yellow] {f}")
                    else:
                        f.unlink()
                    cleaned += 1

    # Clean cache entries (optional - only if explicitly requested)
    console.print(f"[green]{'Would clean' if dry_run else 'Cleaned'} {cleaned} files[/green]")


@app.command(name="config")
def config_show(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Show effective configuration"""
    config = load_config(config_path)
    table = Table(title="Effective Configuration")
    table.add_column("Section", style="cyan")
    table.add_column("Key", style="white")
    table.add_column("Value", style="green")

    sections = {
        "scan": config.scan.model_dump(),
        "ai": config.ai.model_dump(),
        "mineru": config.mineru.model_dump(),
        "obsidian": config.obsidian.model_dump(),
        "database": config.database.model_dump(),
        "api": config.api.model_dump(),
    }
    for section_name, fields in sections.items():
        for key, value in fields.items():
            # Mask sensitive values
            if "token" in key.lower() or "key" in key.lower() or "password" in key.lower():
                value = "***" if value else "(not set)"
            table.add_row(section_name, key, str(value))
    console.print(table)


if __name__ == "__main__":
    app()
