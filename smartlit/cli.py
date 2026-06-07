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


@app.command()
def run(
    config_path: str = typer.Option("config.default.yaml", "--config", "-c", help="配置文件路径"),
    scan_dir: str | None = typer.Option(None, "--scan-dir", "-s", help="覆盖配置中的扫描目录"),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="只扫描不处理，预览待处理文件"),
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
    stats = pipeline.run()

    table = Table(title="处理统计")
    table.add_column("指标", style="cyan")
    table.add_column("数量", style="green", justify="right")
    table.add_row("扫描文件数", str(stats["scanned"]))
    table.add_row("新文件", str(stats["new_files"]))
    table.add_row("重复跳过", str(stats["skipped_duplicates"]))
    table.add_row("成功处理", str(stats["processed"]))
    table.add_row("失败", str(stats["failed"]))
    table.add_row("笔记生成", str(stats["notes_generated"]))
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


if __name__ == "__main__":
    app()
