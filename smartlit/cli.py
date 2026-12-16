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




@sync_app.command("feishu")
def sync_feishu(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
    limit: int = typer.Option(0, "--limit", "-n", help="最多同步条数（0=全部）"),
):
    """手动触发飞书同步"""
    config = load_config(config_path)
    if not config.feishu_sync.enabled:
        console.print("[red]飞书同步未启用，请在配置中设置 feishu_sync.enabled: true[/red]")
        return

    db = Database(config.database.path)
    records = db.get_all_records()
    if limit > 0:
        records = records[:limit]

    if not records:
        console.print("[yellow]没有可同步的文献记录[/yellow]")
        db.close()
        return

    from smartlit.sync.feishu_sync import FeishuSync
    feishu = FeishuSync(config.feishu_sync)

    console.print(f"[blue]开始飞书同步（{len(records)} 条记录）...[/blue]")
    success = 0
    failed = 0
    for i, record in enumerate(records, 1):
        ok = feishu.sync(record)
        if ok:
            success += 1
        else:
            failed += 1
        if i % 10 == 0:
            console.print(f"  进度: {i}/{len(records)} (成功: {success}, 失败: {failed})")

    console.print(f"[green]飞书同步完成: 成功 {success}, 失败 {failed}[/green]")
    db.close()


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
    granularity: str | None = typer.Option(None, "--granularity", "-g", help="提取粒度: minimal(摘要+结论), standard(摘要+方法+结论), full_text(全文)"),
):
    """运行文献处理流水线"""
    config = load_config(config_path)
    if scan_dir:
        config.scan.scan_dir = scan_dir
    if granularity:
        config.ai.default_granularity = granularity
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

    default_config = Path(__file__).with_name("config.default.yaml")
    if not default_config.is_file():  # Source checkout or editable installation.
        default_config = Path(__file__).resolve().parents[1] / "config.default.yaml"
    if default_config.is_file():
        shutil.copy(default_config, output_path)
        console.print(f"[green]配置文件已生成: {output_path}[/green]")
    else:
        console.print("[red]未找到默认配置模板[/red]")
        raise typer.Exit(code=1)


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
    except Exception as exc:
        logging.getLogger("smartlit.cli").warning("CLI operation failed: %s", exc, exc_info=True)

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
    level: str | None = typer.Option(None, "--level", "-l", help="配置级别过滤: basic/advanced/expert"),
):
    """Show effective configuration"""
    config = load_config(config_path)

    if level:
        filtered = config.get_config_level(level)
        table = Table(title=f"Configuration (level={level})")
        table.add_column("Section", style="cyan")
        table.add_column("Key", style="white")
        table.add_column("Value", style="green")
        for section_name, fields in filtered.items():
            if isinstance(fields, dict):
                for key, value in fields.items():
                    if "token" in key.lower() or "key" in key.lower():
                        value = "***" if value else "(not set)"
                    table.add_row(section_name, key, str(value))
            else:
                table.add_row(section_name, "", str(fields))
        console.print(table)
        return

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



# --- Phase 5: Config validate/diff commands ---
@app.command(name="config-validate")
def config_validate(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Validate configuration file and check dependencies"""
    try:
        config = load_config(config_path)
        issues = []
        # Check database path writable
        db_dir = Path(config.database.path).parent
        if not db_dir.exists():
            issues.append(f"Database directory does not exist: {db_dir}")
        # Check scan dir
        if config.scan.scan_dir and not Path(config.scan.scan_dir).exists():
            issues.append(f"Scan directory does not exist: {config.scan.scan_dir}")
        # Check vault path
        if config.obsidian.vault_path and not Path(config.obsidian.vault_path).exists():
            issues.append(f"Vault path does not exist: {config.obsidian.vault_path}")
        # Check API key
        import os
        if config.ai.api_key_env and not os.environ.get(config.ai.api_key_env):
            issues.append(f"API key env var not set: {config.ai.api_key_env}")
        # Check model fallback
        if config.model_fallback.enabled and not config.model_fallback.models:
            issues.append("Model fallback enabled but no models configured")
        # Check prompt optimization
        if config.prompt_optimization.enabled:
            if config.prompt_optimization.mode not in ("structural_only",):
                issues.append(f"Invalid prompt optimization mode: {config.prompt_optimization.mode}")

        if issues:
            console.print("[yellow]Configuration issues found:[/yellow]")
            for issue in issues:
                console.print(f"  - {issue}")
        else:
            console.print("[green]Configuration is valid[/green]")
    except Exception as e:
        console.print(f"[red]Configuration validation failed: {e}[/red]")
        raise typer.Exit(1)


@app.command(name="config-diff")
def config_diff(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Show differences between current and default configuration"""
    from smartlit.config import SmartLitConfig as _SC
    default = _SC()
    try:
        current = load_config(config_path)
    except Exception as e:
        console.print(f"[red]Failed to load config: {e}[/red]")
        raise typer.Exit(1)
    
    default_dict = default.model_dump()
    current_dict = current.model_dump()
    
    diffs = []
    for section in default_dict:
        if section not in current_dict:
            diffs.append((section, "(missing)", ""))
            continue
        d_fields = default_dict[section] if isinstance(default_dict[section], dict) else {}
        c_fields = current_dict[section] if isinstance(current_dict[section], dict) else {}
        for key in d_fields:
            d_val = d_fields.get(key)
            c_val = c_fields.get(key)
            if d_val != c_val:
                diffs.append((section, key, f"{d_val} -> {c_val}"))
    
    if diffs:
        table = Table(title="Configuration Differences")
        table.add_column("Section", style="cyan")
        table.add_column("Key", style="white")
        table.add_column("Default -> Current", style="yellow")
        for section, key, diff in diffs:
            table.add_row(section, key, diff)
        console.print(table)
    else:
        console.print("[green]Configuration matches defaults[/green]")


# --- Phase 5: Prompts generate/improve/validate commands ---
@app.command(name="prompts-generate")
def prompts_generate(
    discipline: str = typer.Argument(..., help="学科名称"),
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Generate a new prompt template for a discipline"""
    from smartlit.prompt_generator import PromptGenerator
    config = load_config(config_path)
    pg = PromptGenerator(model=config.ai.model, api_key_env=config.ai.api_key_env)
    try:
        template = pg.generate_template(discipline)
        console.print(f"[green]Template generated for '{discipline}'[/green]")
        console.print(f"System prompt preview: {template.get('system_prompt', '')[:200]}...")
    except Exception as e:
        console.print(f"[red]Failed to generate template: {e}[/red]")
        raise typer.Exit(1)


@app.command(name="prompts-improve")
def prompts_improve(
    discipline: str = typer.Argument(..., help="学科名称"),
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Improve an existing prompt template based on feedback"""
    from smartlit.prompt_generator import PromptGenerator
    config = load_config(config_path)
    pg = PromptGenerator(model=config.ai.model, api_key_env=config.ai.api_key_env)
    try:
        result = pg.improve_template(discipline)
        console.print(f"[green]Template improved for '{discipline}'[/green]")
        console.print(f"Changes: {result.get('changes', 'N/A')}")
    except Exception as e:
        console.print(f"[red]Failed to improve template: {e}[/red]")
        raise typer.Exit(1)


@app.command(name="prompts-validate-all")
def prompts_validate_all(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """Validate all prompt templates"""
    from smartlit.prompt_manager import PromptManager
    pm = PromptManager(template_dir="prompts")
    templates = pm.list_templates()
    issues = []
    for t in templates:
        if not t.get("system_prompt"):
            issues.append(f"Template '{t['name']}': missing system_prompt")
        if not t.get("user_prompt_template"):
            issues.append(f"Template '{t['name']}': missing user_prompt_template")
    if issues:
        console.print("[yellow]Template issues:[/yellow]")
        for issue in issues:
            console.print(f"  - {issue}")
    else:
        console.print(f"[green]All {len(templates)} templates are valid[/green]")



@app.command()
def guide(
    software: str = typer.Argument(..., help="文献管理工具 (zotero, mendeley, endnote, noteexpress, wanfang, weipu)"),
):
    """显示文献管理工具的导出指南"""
    from smartlit.import_hub import ImportHub
    result = ImportHub.show_guide(software)
    console.print(result)


@app.command()
def collect(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
    interval: int = typer.Option(0, "--interval", "-i", help="轮询间隔（分钟，0=不循环）"),
    scan_dir: str | None = typer.Option(None, "--scan-dir", "-s", help="覆盖配置中的扫描目录"),
):
    """扫描并导入文献（支持轮询模式）"""
    config = load_config(config_path)
    if scan_dir:
        config.scan.scan_dir = scan_dir
    from smartlit.pipeline import Pipeline
    pipeline = Pipeline(config=config)
    if interval > 0:
        console.print(f"[blue]轮询模式: 每 {interval} 分钟扫描一次[/blue]")
        import time
        try:
            while True:
                stats = pipeline.run(resume=True)
                console.print(f"[green]处理完成: {stats}[/green]")
                console.print(f"[dim]等待 {interval} 分钟...[/dim]")
                time.sleep(interval * 60)
        except KeyboardInterrupt:
            console.print("[yellow]轮询已停止[/yellow]")
    else:
        stats = pipeline.run(resume=True)
        console.print(f"[green]处理完成: {stats}[/green]")




@app.command()
def reclassify(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
    force: bool = typer.Option(False, "--force", "-f", help="强制重新分类已分类文献"),
    category: str | None = typer.Option(None, "--category", help="只重新分类指定学科"),
    use_fuzzy: bool = typer.Option(True, "--fuzzy/--no-fuzzy", help="启用模糊匹配"),
):
    """批量重新分类已入库文献"""
    config = load_config(config_path)
    db = Database(config.database.path)

    if category:
        records = [r for r in db.get_all_records() if r.category == category]
    elif force:
        records = db.get_all_records()
    else:
        records = [r for r in db.get_all_records() if not r.category]

    if not records:
        console.print("[yellow]没有需要重新分类的文献[/yellow]")
        return

    console.print(f"[blue]开始分类 {len(records)} 篇文献...[/blue]")

    classifier = DocumentClassifier(config=config.classifier)

    # First pass: fuzzy match against existing classified records
    if use_fuzzy:
        classified = [r for r in db.get_all_records() if r.category and r not in records]
        fuzzy_count = 0
        for record in records:
            if not record.title:
                continue
            fuzzy_result = classifier.fuzzy_classify(record.title, classified, similarity_threshold=config.classifier.fuzzy_similarity_threshold)
            if fuzzy_result:
                record.category = fuzzy_result.category
                record.classification_confidence = fuzzy_result.confidence
                record.classification_method = fuzzy_result.method
                record.research_tags = fuzzy_result.research_tags
                db.upsert_record(record)
                fuzzy_count += 1
        console.print(f"[green]模糊匹配分类: {fuzzy_count} 篇[/green]")
        records = [r for r in records if not r.category or force]

    # Second pass: AI/rule classification for remaining
    def _progress(current, total):
        console.print(f"  分类进度: {current}/{total}", end="\r")

    results = classifier.batch_classify(records, force=force, progress_callback=_progress)

    classified_count = 0
    for record, result in zip(records, results):
        if result.method != "skipped":
            record.category = result.category
            record.classification_confidence = result.confidence
            record.classification_method = result.method
            record.research_tags = result.research_tags
            record.archive_folder = result.archive_folder
            db.upsert_record(record)
            classified_count += 1

    console.print(f"[green]分类完成: {classified_count} 篇文献已分类[/green]")
    db.close()




@app.command(name="obsidian-build-graph")
def obsidian_build_graph(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
    incremental: bool = typer.Option(False, "--incremental", "-i", help="增量更新聚合页（只修改有变化的页面）"),
):
    """构建/更新 Obsidian 知识图谱"""
    config = load_config(config_path)
    db = Database(config.database.path)
    records = db.get_all_records()

    if not records:
        console.print("[yellow]数据库中没有文献记录[/yellow]")
        db.close()
        return

    console.print(f"[blue]正在构建知识图谱（{len(records)} 篇文献）...[/blue]")

    from smartlit.obsidian_output import ObsidianWriter
    writer = ObsidianWriter(
        vault_path=config.obsidian.vault_path,
        output_folder=config.obsidian.output_folder,
        link_style=config.obsidian.link_style,
        generate_author_pages=config.obsidian.generate_author_pages,
        generate_topic_pages=config.obsidian.generate_topic_pages,
        generate_journal_pages=config.obsidian.generate_journal_pages,
        generate_year_pages=config.obsidian.generate_year_pages,
        generate_moc=config.obsidian.generate_moc,
        author_folder=config.obsidian.author_folder,
        topic_folder=config.obsidian.topic_folder,
        journal_folder=config.obsidian.journal_folder,
        year_folder=config.obsidian.year_folder,
    )

    if incremental:
        # For incremental, use all records as changed (full DB context)
        generated = writer.build_graph_incremental(records, records)
    else:
        generated = writer.build_graph(records)

    for page_type, paths in generated.items():
        if paths:
            console.print(f"[green]{page_type}: {len(paths)} 个页面已生成[/green]")

    console.print("[green]知识图谱构建完成[/green]")
    db.close()




# --- Phase 2.2: Index commands ---
index_app = typer.Typer(name="index", help="向量索引管理命令")


@index_app.command("rebuild")
def index_rebuild(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
    limit: int = typer.Option(0, "--limit", "-n", help="限制重建数量（0=全部）"),
    reset: bool = typer.Option(False, "--reset", "-r", help="重建前清空现有索引"),
):
    """从已完成的文献记录重建向量索引"""
    from smartlit.vector_store import VectorStore
    from smartlit.models import ProcessingStatus

    config = load_config(config_path)
    db = Database(config.database.path)
    records = [r for r in db.get_all_records() if r.status == ProcessingStatus.COMPLETED]
    if limit > 0:
        records = records[:limit]

    if not records:
        console.print("[yellow]数据库中没有已完成的文献记录[/yellow]")
        db.close()
        return

    if reset:
        console.print("[blue]正在清空现有索引...[/blue]")

    store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)

    if reset:
        store.reset()
        store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)

    if not store.available:
        console.print("[red]ChromaDB 不可用，无法重建索引[/red]")
        db.close()
        return

    console.print(f"[blue]正在为 {len(records)} 篇文献重建向量索引...[/blue]")
    count = store.rebuild_from_records(records)
    console.print(f"[green]重建完成: {count} 篇文献已索引[/green]")
    db.close()


@index_app.command("status")
def index_status(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c"),
):
    """查看向量索引状态"""
    from smartlit.vector_store import VectorStore

    config = load_config(config_path)
    store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)
    status = store.status(enabled=config.vector_store.enabled)
    table = Table(title="向量索引状态")
    table.add_column("指标", style="cyan")
    table.add_column("值", style="green")
    for key, value in status.to_dict().items():
        table.add_row(key, str(value))
    console.print(table)


app.add_typer(index_app, name="index")

if __name__ == "__main__":
    app()
