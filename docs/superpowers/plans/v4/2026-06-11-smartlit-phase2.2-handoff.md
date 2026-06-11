# SmartLit V4.0 Phase 2.2 实施交接文档

> **日期:** 2026-06-11
> **继承自:** Phase 0 GA 就绪交接文档 → 本次 Phase 2.2 实施
> **当前分支:** `codex/phase2-compatibility`
> **版本:** `4.0.0`
> **测试:** 1318 passed, 0 failed（全量约 82-156s）
> **上一份交接文档:** `docs/superpowers/plans/v4/2026-06-11-smartlit-phase0-ga-handoff.md`

> **For agentic workers: 这是承上启下的完整交接文档。请先完整阅读本文档，理解已完成的工作和项目状态。不要重复已完成的工作。**

---

## 目录

1. [项目背景](#1-项目背景)
2. [本次会话完成的工作](#2-本次会话完成的工作)
3. [测试环境与关键配方](#3-测试环境与关键配方)
4. [关键技术决策](#4-关键技术决策)
5. [已知问题与技术债](#5-已知问题与技术债)
6. [剩余任务清单](#6-剩余任务清单)
7. [新对话启动指南](#7-新对话启动指南)

---

## 1. 项目背景

SmartLit V4.0 是一个**学术文献智能处理系统**，包含 9 阶段流水线（格式转换 → 质量校验 → PDF 清洗 → 语言检测 → PDF 解析 → AI 提取 → 质量评估 → 学科分类 → Obsidian 保存 + ChromaDB 向量索引）。

### 1.1 技术栈速览

| 组件 | 技术 | 说明 |
|------|------|------|
| 运行时 | Python 3.11 | 3.14 不兼容 Pydantic |
| 配置 | Pydantic v2 + YAML | 多 profile 支持 + 环境变量覆盖 |
| 数据库 | SQLite | 状态跟踪，check_same_thread=False |
| 向量库 | ChromaDB >=0.5 | 语义检索，持久化存储 |
| AI 调用 | LiteLLM + Instructor | 多模型切换，结构化输出 |
| PDF 处理 | MinerU (Cloud API) | 主要解析后端 |
| CLI | Typer + Rich | 命令行界面 |

### 1.2 会话历程

- **Phase 0 GA 冲刺**（上一会话）：12 个 P0 任务 — MemoryPool、VectorStore 生产增强、RAG 4 层架构、CAJ 解析、Pipeline 集成、测试修复
- **Phase 0 补遗 + Phase 2.2**（本次会话）：MemoryPool 测试、E2E 测试加速、Index CLI 集成

---

## 2. 本次会话完成的工作

### 2.1 任务一：MemoryPool 单元测试（Phase 0 补遗，高优先级）

**背景**: `tests/test_memory_pool.py` 不存在。虽然 MemoryPool 代码简单（218 行），但仍需要单元测试。

**新增文件**: `tests/test_memory_pool.py` — 29 个测试用例，7 个测试类

| 测试类 | 用例数 | 覆盖内容 |
|--------|--------|----------|
| `TestInit` | 5 | 默认/自定义参数、gc_threshold 钳制、gc_baseline 计算、初始状态 |
| `TestRecordBaseline` | 2 | baseline 设置、snapshot 返回 |
| `TestMaybeGc` | 5 | 无 psutil 时 no-op、阈值触发 gc、90% 预触发 gc、阈值以下不触发、psutil 异常回退 |
| `TestRecordBatch` | 4 | stats 更新、峰值追踪、批次计数、硬限制告警 |
| `TestLeakDetection` | 4 | 连续增长触发 leak 告警、内存减少后计数器重置、无增长无告警、告警消息格式 |
| `TestStats` / `TestSerialization` | 5 | stats 属性、to_dict 序列化、leak_warnings 上限 5 条、浮点舍入 |
| `TestEdgeCases` | 3 | 零上限、负阈值、无 baseline 时 record_batch |

**关键测试模式（无 psutil 场景）**:
```python
def test_without_psutil_never_triggers(self):
    pool = MemoryPool(memory_limit_mb=500, gc_threshold_mb=400)
    with patch("smartlit.memory_pool._HAS_PSUTIL", False):
        assert pool._current_rss_mb() == 0.0
        assert pool.maybe_gc() is False
```

**结果**: 29/29 passed (0.48s)

### 2.2 任务二：E2E 测试加速（Phase 0 补遗，中优先级）

**背景**: 交接文档指出 B01-B09 测试只 mock 了 3 个组件（pdf_processor、ai_engine、obsidian_writer），假 PDF 在各阶段触发 PyMuPDF/pikepdf 异常堆积，导致性能下降。

**分析结果**:

| 测试 | 文件数 | 原耗时 | 是否需修复 |
|------|--------|--------|-----------|
| A01 | 1 PDF | 1.70s | ✅ |
| A02-A10 | 1 PDF each | 0.5-0.8s | ✅ (A08 除外，异常路径) |
| B01 | 10 PDF | 9.88s | ✅ |
| B02 | 4 PDF | 3.76s | ✅ |
| B03 | - | - | ❌ 纯 controller 测试 |
| B04 | 5 PDF | 3.14s | ✅ |
| B05 | 1 PDF | 1.01s | ✅ |
| B06-B07 | - | - | ❌ 非 pipeline 测试 |
| B08 | 2 PDF | 1.09s | ✅ |
| B09 | 0 | - | ❌ 空目录 |
| B10 | 50 PDF | 已修复 | ✅ (上一会话已修) |

**修复方法**: 给所有使用了 `_seed_papers` 创建假 PDF 的测试添加完整 7-mock：
- 新增 mock: `pdf_cleaner.clean`, `language_detector.detect`, `classifier.classify_with_tags`, `vector_store.add_documents`
- 将 `DetectionResult` 和 `ClassificationResult` 的 inline import 提升到文件顶部

**修改文件**: `tests/test_e2e_scenarios.py` — 约 15 处 `with patch.object(...)` 扩增

**完整 7-mock 配方**:
```python
with \
  patch.object(pipe.pdf_processor, "process", return_value=parse_result), \
  patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
  patch.object(pipe.obsidian_writer, "write", return_value=note_path), \
  patch.object(pipe.pdf_cleaner, "clean", return_value=None), \
  patch.object(pipe.language_detector, "detect", return_value=DetectionResult(
      language="ch", needs_ocr=False, confidence=1.0,
      chars_per_page=200, printable_ratio=0.95,
  )), \
  patch.object(pipe.classifier, "classify_with_tags", return_value=ClassificationResult(
      category="other", confidence=0.5, method="rule",
      research_tags=["test"], archive_folder="未分类",
  )), \
  patch.object(pipe.vector_store, "add_documents", return_value=0):
    stats = pipe.run()
```

**效果**: 全量测试从 ~163s 降到 ~82s（近乎 2 倍提速）

### 2.3 任务三：P2.2 文献向量化 CLI（高优先级）

**背景**: VectorStore 和 `rebuild_from_records()` 已实现，`cli.py` 中已有 `index_app` 框架但存在严重问题：
1. 中文字符全局乱码（GBK 编码问题）
2. `index rebuild` 使用 `r.status.value == 'completed'` 字符串比较而非枚举
3. 缺失 `--reset` 选项
4. 缺失 `collect` 命令中调用了不存在的 `_load_config()`（实际应为 `load_config()`）

**修改文件**: `smartlit/cli.py`

| 变更 | 说明 |
|------|------|
| `index rebuild` | 修复乱码，添加 `--reset` 选项，改用 `ProcessingStatus.COMPLETED`，新增 ChromaDB 可用性检查 |
| `index status` | 修复乱码和中文字段名 |
| `guide` | 修复乱码 |
| `collect` | 修复乱码 + 修复 `_load_config()` → `load_config()` bug |

**新增文件**: `tests/test_index_commands.py` — 9 个测试用例

| 测试类 | 用例数 | 覆盖内容 |
|--------|--------|----------|
| `TestIndexHelp` | 3 | help 显示、rebuild 选项、status 帮助 |
| `TestIndexRebuild` | 4 | 无记录提示、正常重建、`--limit` 限制、`--reset` 清空 |
| `TestIndexStatus` | 2 | 状态显示、ChromaDB 不可用场景 |

**额外修复**: `tests/test_vector_store.py::test_cli_index_commands` — 断言从英文标题改为中文标题

**结果**: 9/9 passed (3.90s)

---

## 3. 测试环境与关键配方

### 3.1 运行命令

```bash
工作目录: C:\Users\庸\Documents\文献解析综述库
Python: py -3.11
测试特定: py -3.11 -m pytest tests/test_xxx.py -x -v
全量测试: py -3.11 -m pytest tests/ -v  # 1318 tests, ~82-156s
```

### 3.2 E2E 测试 7-mock 配方（关键！）

**所有创建了假 PDF 的测试必须使用完整 7-mock**，否则假 PDF 触发 PyMuPDF/pikepdf 异常堆积，单测变压力测试。

涉及文件：`test_e2e_scenarios.py`（A01-A10, B01-B10 中所有 `_seed_papers()` 调用）

### 3.3 MemoryPool 测试配方

```python
# 无 psutil 时 _current_rss_mb() = 0.0
pool = MemoryPool(memory_limit_mb=500)
assert pool._current_rss_mb() == 0.0  # 无 psutil

# Mock _current_rss_mb 控制内存值
with patch.object(pool, "_current_rss_mb", return_value=100.0):
    pool.record_baseline()

# Mock gc.collect 验证触发
with patch("smartlit.memory_pool.gc.collect", return_value=42) as mock_gc:
    assert pool.maybe_gc() is True
```

### 3.4 Index CLI 测试配方

```python
from typer.testing import CliRunner
from smartlit.cli import app

runner = CliRunner()
result = runner.invoke(app, ["index", "rebuild", "--config", str(config_file)])
assert result.exit_code == 0
```

**注意**: VectorStore 在 cli.py 的函数体内 import，所以要 mock 时路径为 `smartlit.vector_store.VectorStore`，而非 `smartlit.cli.VectorStore`。

---

## 4. 关键技术决策

### 4.1 已确认的不可更改决策

1. **MinerU 用 Cloud API** — Agent API 免 token（10MB/20页，超限自动分块），v4 API 需 token
2. **Python 3.11** — 用 `py -3.11` 运行
3. **所有外部 API 调用必须 mock** — litellm, instructor, chromadb 等
4. **Windows 环境** — CLI 避免 emoji，注意 GBK 编码
5. **Optional imports** — litellm, instructor, chromadb, psutil 等全是可选
6. **SQLite check_same_thread=False** — 支持 ThreadPoolExecutor 并发
7. **假 PDF 必须 7-mock** — 否则 E2E 测试变成压力测试

### 4.2 本次采纳的决策

1. **index rebuild --reset** — 重建前清空索引，避免重复条目。reset 后需新建 VectorStore 实例（因为 reset() 会 `close()` client）
2. **CLI 中 VectorStore 懒导入** — `from smartlit.vector_store import VectorStore` 在函数体内，避免启动时依赖 chromadb
3. **A07 第二次运行只需要 3-mock** — 文件 hash 已在 DB 中，跳过发生在 stage 之前，无需额外 mock

---

## 5. 已知问题与技术债

### 5.1 当前已知问题

1. **MemoryPool 无 psutil 时完全失效** — `_current_rss_mb()` 返回 0.0，gc 永不触发。需用户 `pip install psutil`
2. **`test_format_converter.py` 有 1 个 DeprecationWarning** — pytest 8.0 的 `ignore:with_message` 变更
3. **cli.py 仍有其他乱码？** — 已修复 `guide`, `collect`, `index` 命令，但可能还有其他未发现的 GBK 乱码命令
4. **Index CLI `--limit` 实现基于 get_all_records() 后切片** — 大量记录时内存效率低，但可接受

### 5.2 技术债

1. **`conftest.py` 为空** — 很多测试文件重复定义 helper 函数
2. **`_make_knowledge()` / `_make_parse_result()` 测试数据生成函数重复** — 在 `test_e2e_scenarios.py` 和 `test_integration.py` 中重复定义
3. **`SmartLitConfig` 类过于庞大** — 20+ 子配置，`config.py` 626 行
4. **`LiteratureRecord.original_path` 是 `Path` 类型但不是 str** — 遇到 JSON 序列化问题时需 `default=str`

---

## 6. 剩余任务清单

### Phase 0 补遗

| 任务 | 优先级 | 说明 |
|------|--------|------|
| VectorStore 压力测试 | 低 | 当前 `test_integration.py` 只有 30 文件的压力测试 |

### Phase 1（V3 深化收尾）

| 编号 | 任务 | 优先级 |
|------|------|--------|
| P1.2 | 文件预检区分云端/本地后端阈值 | 中 |
| P1.7 | 质量评分 AI 自评 + 引用可追溯 | 中 |
| P1.8 | 学科检测与分类体系统一（13+1 种对齐） | 中 |
| P1.3 | Obsidian 聚合页增量更新 | 低 |
| P1.4 | 模糊匹配阈值可配置化 | 低 |
| P1.6 | 配置项三级分层管理 | 低 |
| P1.9 | 提示词 Hybrid 策略可配置化 | 低 |
| P1.5 | 飞书对接可用性验证 | 低 |

### Phase 2（V4 基础设施）

| 编号 | 任务 | 优先级 | 说明 |
|------|------|--------|------|
| P2.2 | 文献向量化 pipeline + CLI | ✅ **已完成** |
| P2.3 | WebSocket 进度推送增强 | 中 |
| P2.4 | API 端点审计与补齐 | 中 |
| P2.5 | 统一错误响应格式 `{success, data, error}` | 中 |
| P2.6 | 认证机制完善（Bearer Token + 过期刷新） | 低 |
| P2.1 | ChromaDB 集成 | ✅ **已完成** |

### Phase 3（Gradio Web UI + RAG）

| 编号 | 任务 | 优先级 |
|------|------|--------|
| P3.1 | Gradio Web UI 主面板 | **高** |
| P3.2 | RAG 问答界面 | **高**（RAGEngine 已有） |
| P3.3 | 综述生成界面 | 中（SynthesisEngine 已有） |
| P3.4 | 系统管理界面 | 中 |
| P3.5 | E2E 测试 | 中 |

### Phase 4 + Phase 5（部署/发布）

| 编号 | 任务 | 优先级 |
|------|------|--------|
| P4.1-P4.3 | 一键部署脚本 / Docker / CI/CD | 低 |
| P5.1-P5.3 | 版本号确认 / CHANGELOG / GitHub Release | 低 |

---

## 7. 新对话启动指南

### 7.1 推荐的下一个任务

按优先级排列，推荐从以下任务中选择：

1. **P3.1 Gradio Web UI 主面板**（高）— 用户可见的最大功能点，RAGEngine、SynthesisEngine 等基础设施已就绪
2. **P1.2 文件预检区分云端/本地后端阈值**（中）— 提升健壮性
3. **P2.4 API 端点审计与补齐**（中）— 补齐 REST API 能力

### 7.2 发送给新对话的内容

```
继续 SmartLit V4.0 开发。
之前已完成：
- Phase 0 GA 12 个 P0 任务（MemoryPool、VectorStore 生产增强、Self-RAG 4 层、CAJ 解析等）
- Phase 0 补遗：MemoryPool 单元测试（29 个）、E2E 测试加速（7-mock，全量从 ~163s 降至 ~82s）
- Phase 2.2：index rebuild CLI（--reset 选项、乱码修复、9 个测试）

请先完整阅读交接文档，理解项目架构后再开始开发：
C:\Users\庸\Documents\文献解析综述库\docs\superpowers\plans\v4\2026-06-11-smartlit-phase2.2-handoff.md

完成后继续下一个任务。
```

### 7.3 新对话第一个动作

```bash
cd "C:/Users/庸/Documents/文献解析综述库"
py -3.11 -m pytest tests/ -x -v  # 先确认测试全过（1318 tests）
```

### 7.4 快速参考卡片

```yaml
工作目录: C:\Users\庸\Documents\文献解析综述库
分支: codex/phase2-compatibility
Python: py -3.11
测试: py -3.11 -m pytest tests/ -x -v
全量测试: py -3.11 -m pytest tests/ -v  # 1318 tests, ~82-156s
提交: 直接提交，不需过问
备份: 改动前 git stash 或 git branch backup/xxx
CLI: smartlit --help
入口: smartlit/cli.py → smartlit/pipeline.py → _process_single()
```

### 7.5 关键提醒

- **所有改动前先 git 备份**
- **Windows 环境**：emoji 不能直接用、注意 GBK 编码、PowerShell 用 `;` 不用 `&&`
- **测试假 PDF 一定要 mock 7 个组件**，否则单测变压力测试
- **psutil 不是硬依赖**，无 psutil 时 MemoryPool 返回 0.0
- **VectorStore 在 cli.py 中是函数内 import**，mock 时路径为 `smartlit.vector_store.VectorStore`
- **1318 个测试**覆盖了从 Phase 1 到 Phase 5 的所有功能，任何新 pipeline 阶段必须加 mock

---

## 附：本次会话作者的话

1. **乱码问题的教训** — `cli.py` 的 GBK 乱码不是运行时错误（Python 的 identifier 不会乱码），但会影响 CLI help 的可读性和 `--help` 输出。如果继续扩展 CLI，建议统一检查所有中文 docstring 和 help 字符串。

2. **7-mock 是硬性要求** — 任何创建假 PDF 的新测试都必须遵循这个模式。不遵循的代价是 CI 超时崩溃。10 个文件不 mock = ~10s，mock 后 = ~1s。50 个文件 = 48s vs 5.3s。

3. **P2.2 的 index rebuild 设计简约** — 没有做进度条、批量写入反馈等复杂 UI，原因是 ChromaDB 的 `add_documents` 已有内部批量处理（`batch_size` 控制）。CLI 只负责读取 DB records 和调用 store 方法，符合单一职责。

4. **下一个高价值目标是 Web UI（P3.1-P3.2）** — 后端基础设施足够坚固：9 阶段 pipeline、RAGEngine、SynthesisEngine、ChromaDB 向量索引、MemoryPool 内存管理都已就绪。Gradio Web UI 能给用户带来最直观的价值。
