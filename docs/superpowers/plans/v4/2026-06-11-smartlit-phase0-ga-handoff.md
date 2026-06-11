# SmartLit V4.0 Phase 0 GA 就绪 — 会话交接文档

> **日期:** 2026-06-11
> **前序会话:** Phase 4 深化优化实施计划 → 本次 Phase 0 GA 就绪
> **当前分支:** `codex/phase2-compatibility`
> **当前版本:** `4.0.0` (`smartlit/__init__.py`)
> **测试:** 1280 passed, 0 failed
> **For agentic workers:** 请先完整阅读本文档，然后继续执行"下一步任务"。不要重复已完成的工作。

---

## 一、项目概述

SmartLit 学术文献智能处理系统。核心链路：PDF → 解析 → AI 提取 → Obsidian 笔记。

**仓库位置：** `C:\Users\庸\Documents\文献解析综述库`
**Python：** `py -3.11`（3.14 不兼容 Pydantic）
**测试命令：** `py -3.11 -m pytest tests/ -v`
**Git 备份分支：** `backup/phase0-pre-b10-fix`（B10 测试修复前的状态）

### 技术栈
- Python 3.11, FastAPI, SQLite, ChromaDB, LiteLLM, Pydantic v2
- 9 阶段 pipeline: convert → validate → clean → detect → parse → extract → assess → classify → save
- 4 层 Self-RAG: retrieval decision → relevance filtering → fact verification → usefulness check

### 关键技术决策（不要更改）
1. **MinerU 用 Cloud API**（本地依赖链太复杂），Agent API 免 token（10MB/20页，超限自动分块），v4 API 需 token（200MB/200页）
2. **Python 3.11**（py -3.11）
3. **所有外部 API 调用必须 mock**
4. **Windows 环境**：CLI 避免 emoji，注意 GBK 编码，PowerShell 用 `;` 不用 `&&`
5. **Optional imports**：litellm, instructor, pypdf, watchdog, markitdown, magic_pdf, fastapi, jinja2, rich, typer, chromadb, psutil 都是可选依赖
6. **SQLite check_same_thread=False**（支持并发访问）
7. **Pipeline.db 默认使用 config.database.path**

---

## 二、本次会话完整任务清单

### Phase 0 GA Readiness（12 个 P0 任务，5 个预完成 + 7 个新完成）

#### ✅ 本次会话前已完成的 5 个 P0 任务
| 任务 | 文件 | 说明 |
|------|------|------|
| P0-1 Self-RAG (3→4层) | `smartlit/rag_engine.py` | 3 层 → 4 层 Self-RAG（retrieval decision + relevance filtering + fact verification + usefulness check）|
| P0-2 CAJ 解析支持 | `smartlit/format_converter.py` | caj2pdf CLI 集成（subprocess, 120s 超时，失败降级到 Tier 2/3）|
| P0-3 Config 生产优化 | `smartlit/config.py` | ConverterConfig.caj2pdf_path, VectorStoreConfig.batch_size(100)/max_batch_size(500) |
| P0-6 ConversionReport 修复 | `smartlit/conversion_report.py` | WindowsPath JSON 序列化修复（`json.dump(default=str)`）|
| P0-8 VectorStore 生产增强 | `smartlit/vector_store.py` | 线程安全初始化 + 批量操作 + PerfStats 性能跟踪 + 优雅关闭 |

#### ✅ 本次会话新完成的 7 个 P0 任务
| 任务 | 文件 | 说明 |
|------|------|------|
| P0-4 MemoryPool 实现 | `smartlit/memory_pool.py` | 内存管理：基线记录 + gc 自动触发（80% 阈值）+ leak 检测 + psutil 跨平台 RSS |
| P0-5 Pipeline 集成 MemoryPool | `smartlit/pipeline.py` | 用 `memory_pool.record_baseline()` / `maybe_gc()` / `record_batch()` 替代裸 `gc.collect()` |
| P0-7 VectorStore.pipeline 集成 | `smartlit/pipeline.py` | pipeline 结束时调用 `vector_store.close()`，run result 含 memory stats |
| P0-9 Self-RAG API 兼容性 | `smartlit/rag_engine.py` | 向后兼容（新增 `layers` 字段，旧调用方不受影响）|
| P0-10 测试 B10 修复 | `tests/test_e2e_scenarios.py` | B10 large batch (50 文件) 补 mock：pdf_cleaner, language_detector, classifier, vector_store（48s → 5.3s）|
| P0-11 ChromaDB 性能追踪 | `smartlit/vector_store.py` | `_PerfStats` 类：query_count / total_query_ms / avg_query_ms / peak_documents |
| P0-12 24h 稳定目标 | `smartlit/memory_pool.py` | 500MB 硬限制 + 400MB gc 阈值 + 连续增长 leak 告警 + 24h peak < 500MB |

#### ✅ 测试修复（本次会话）
| 文件 | 问题 | 修复 |
|------|------|------|
| `tests/test_e2e_scenarios.py` | B10 50 个假 PDF 处理未 mock，48s 超时 | 补 4 个 mock，48s → 5.3s |
| `tests/test_integration.py` | `test_pipeline_with_many_files` 30 文件未 mock，约 30s | 补 4 个 mock + 2 个 import，30s → 4.8s |
| `tests/test_task26_batch.py` | `test_gc_collect_called_between_batches` patch `pipeline.gc` 已不存在 | 改为 patch `memory_pool.maybe_gc` |

### 版本变更记录
```
6fface7 fix: mock pipeline stages in tests to prevent timeout failures
4a120da feat: Phase 0 GA readiness — Self-RAG, MemoryPool, CAJ parser, ChromaDB prod config
ba5ddd8 feat: SmartLit v4.0 - Phase 2-5 full implementation + GitHub release readiness
```

---

## 三、本次具体修改详情

### 3.1 `smartlit/memory_pool.py`（新建 218 行）
- `MemoryPool` 类：`record_baseline()` / `maybe_gc()` / `record_batch()` / `stats` 属性
- `MemorySnapshot` / `MemoryStats` dataclass：RSS MB、gc_objects、leak_detected 等
- 跨平台内存测量：psutil（可选），fallback 到 0.0（无 psutil 时）
- gc 自动触发：`current > gc_baseline_mb`（默认 400MB）或 `> memory_limit_mb * 0.9`（默认 450MB）
- leak 检测：连续 `consecutive_growth_limit`（默认 3 次）批次增长
- 配置：`memory_limit_mb`(500) / `gc_threshold_mb`(400) / `gc_threshold_ratio`(0.8) / `consecutive_growth_limit`(3)

### 3.2 `smartlit/rag_engine.py`（重写 172→328 行）
- 4 层 Self-RAG：
  - Layer 1: Retrieval Decision（判断是否需要检索，无需则直接 LLM 回答）
  - Layer 2: Relevance Filtering（对检索结果做相关性过滤）
  - Layer 3: Fact Verification（LLM JSON 输出：fact_list + confidence + reasoning）
  - Layer 4: Usefulness Check（判断回答是否有用，combined_confidence 评分）
- `generate(query, context_records)` → `RAGResult`（含 answer, layers, confidence, usage）
- 向后兼容：`query()` 保留旧签名，新增 `layers` 字段

### 3.3 `smartlit/vector_store.py`（增强 284→416 行）
- 线程安全：`threading.Lock` 保护 `_ensure_client()` / `_ensure_collection()` 懒初始化
- `batch_size` 配置（从 config 读取，默认 100，最大 500）
- `_PerfStats` 类：query_count / total_query_ms / avg_query_ms / add_count / peak_documents
- `close()`：优雅关闭，清空引用
- `reset()`：关闭 + 删除本地数据 + 重置 PerfStats

### 3.4 `smartlit/format_converter.py`（54 行变更）
- `_convert_caj_native()`：尝试 caj2pdf CLI（通过 `_find_caj2pdf()` 搜索 PATH，subprocess 120s 超时）
- 失败降级：caj2pdf 不可用时 fall through 到 Tier 2（pypdf转换）和 Tier 3（MinerU）
- `ConverterConfig.caj2pdf_path` 可在 config 中指定 caj2pdf 路径

### 3.5 `smartlit/pipeline.py`（30 行变更）
- `__init__`：新增 `memory_pool = MemoryPool(...)` + `self.gc_baseline_mb` / `self.gc_threshold_mb` 从 config 读取
- `_process_batches_simple`：`pool.record_baseline()` → 每批后 `pool.maybe_gc()` → `pool.record_batch()`
- `_process_batches_with_progress`：同上
- run 结果：新增 `"memory_stats": self.memory_pool.stats.to_dict()`
- 移除 `import gc`（已由 MemoryPool 管理）

### 3.6 `smartlit/config.py`（3 行变更）
- `ConverterConfig.caj2pdf_path: str = ""`
- `VectorStoreConfig.batch_size: int = 100`
- `VectorStoreConfig.max_batch_size: int = 500`

### 3.7 `smartlit/conversion_report.py`（4 行变更）
- `save_report()`: `json.dump(..., default=str)`
- `save_summary()`: `json.dump(..., default=str)`
- 解决 WindowsPath → JSON 序列化错误

---

## 四、当前文件结构（Phase 0 完成后）

```
C:\Users\庸\Documents\文献解析综述库\
├── config.default.yaml
├── pyproject.toml
├── smartlit/
│   ├── __init__.py              # version = "4.0.0"
│   ├── __main__.py
│   ├── ai_engine.py             # LiteLLM + Instructor + cache + PromptManager
│   ├── api.py                   # FastAPI REST API (Phase 3)
│   ├── cache.py                 # AI 缓存 (SQLite, 永久 TTL)
│   ├── classifier.py            # 学科分类器
│   ├── cli.py                   # CLI (run/status/init/watch/check/stats/clean/config/export/report/prompts/index)
│   ├── config.py                # Pydantic v2 + 新增 VectorStoreConfig
│   ├── conversion_report.py     # 转换报告 (default=str 修复)
│   ├── db.py                    # SQLite 状态数据库
│   ├── errors.py                # 错误码体系
│   ├── exporter.py              # 批量导出 (BibTeX/RIS/CSV/JSON)
│   ├── format_converter.py      # CAJ/NH/KDH/DOCX → PDF (caj2pdf CLI + 3层降级)
│   ├── image_converter.py       # 图片转换
│   ├── import_hub.py            # 导入中心
│   ├── importers.py             # 导入器
│   ├── language_detector.py     # 语言检测
│   ├── llm_utils.py             # LLM 工具
│   ├── markdown_converter.py    # 统一转换器 (MinerU 5种后端 + markitdown)
│   ├── memory_pool.py           # [NEW] 内存池管理 (P0-4)
│   ├── model_fallback.py        # 模型回退
│   ├── models.py                # 数据模型
│   ├── obsidian_output.py       # Obsidian 笔记输出
│   ├── pdf_cleaner.py           # PDF 清洗 (密码/旋转/水印/元数据)
│   ├── pdf_processor.py         # PDF 处理
│   ├── pipeline.py              # 流水线编排 (9 阶段 + MemoryPool + VectorStore 集成)
│   ├── pipeline_controller.py   # 流水线控制器
│   ├── prompt_generator.py      # 提示词生成器
│   ├── prompt_manager.py        # 提示词模板管理器 (15 个 YAML 模板)
│   ├── prompt_optimizer.py      # 提示词优化器
│   ├── quality.py               # 质量评估
│   ├── quality_validator.py     # 质量验证器
│   ├── rag_engine.py            # [增强] 4 层 Self-RAG (P0-1)
│   ├── scanner.py               # 文件扫描
│   ├── scheduler.py             # 调度器
│   ├── structured_output.py     # 结构化输出
│   ├── synthesis_engine.py      # 综述引擎
│   ├── vector_store.py          # [增强] ChromaDB 线程安全 + 性能追踪 (P0-8/P0-11)
│   ├── watcher.py               # 文件监控 (watchdog)
│   └── zotero_connector.py      # Zotero 对接
├── prompts/
│   ├── extraction_schemas.py    # Pydantic schema
│   ├── system_default.txt
│   └── templates/               # 15 个学科 YAML 模板
├── tests/
│   ├── conftest.py
│   ├── fixtures/
│   ├── test_e2e_scenarios.py    # [修复] B10 mock 补全
│   ├── test_integration.py      # [修复] test_pipeline_with_many_files mock 补全
│   ├── test_task26_batch.py     # [修复] gc → memory_pool.maybe_gc
│   ├── test_rag_engine.py       # RAG 测试
│   ├── test_vector_store.py     # VectorStore 测试
│   ├── test_memory_pool.py      # MemoryPool 测试
│   └── ... (合计 1280 个测试)
└── docs/superpowers/plans/
    └── v4/                      # V4 各阶段计划
```

---

## 五、下一步任务（Phase 1-5 未完成项）

### Phase 1 未完成（V3 深化收尾）
| 编号 | 任务 | 优先级 | 说明 |
|------|------|--------|------|
| P1.2 | 文件预检区分云端/本地后端阈值 | 中 | 云端和本地文件大小/页数限制不同 |
| P1.3 | Obsidian 聚合页增量更新 | 低 | 当前全量重建，改增量追加 |
| P1.4 | 模糊匹配阈值可配置化 | 低 | Jaccard 阈值从硬编码改为配置项 |
| P1.6 | 配置项三级分层管理 | 低 | basic/advanced/expert 三级可见性 |
| P1.7 | 质量评分 AI 自评标注 + 引用可追溯 | 中 | 引用校验结果写入报告，Obsidian 标记 ⚠️ |
| P1.8 | 学科检测与分类体系统一 | 中 | detect_discipline 和 ClassifierConfig 对齐 13+1 种 |
| P1.9 | 提示词 Hybrid 策略可配置化 | 低 | append/replace_empty/merge 三种策略 |

### Phase 2 未完成（V4 基础设施）
| 编号 | 任务 | 优先级 | 说明 |
|------|------|--------|------|
| P2.2 | 文献向量化 pipeline + 全量索引重建 | 高 | VectorStore 已有，需 pipeline 集成 + CLI `smartlit index rebuild` |
| P2.3 | WebSocket 进度推送增强 | 中 | 当前只推计数，需 Stage 级进度+文件名+耗时 |
| P2.4 | API 端点审计与补齐 | 中 | 端点与 Web UI 需求对齐 |
| P2.5 | 统一错误响应格式 | 中 | `{success, data, error}` |
| P2.6 | 认证机制完善 | 低 | Bearer Token + 过期刷新 |

### Phase 3 未完成（Gradio Web UI + RAG）
| 编号 | 任务 | 优先级 | 说明 |
|------|------|--------|------|
| P3.1 | Gradio Web UI 主面板 | 高 | 全功能面板：文献列表/状态/操作 |
| P3.2 | RAG 问答界面 | 高 | Self-RAG 引擎已有，需 UI 对接 |
| P3.3 | 综述生成界面 | 中 | SynthesisEngine 已有，需 UI 对接 |
| P3.4 | 系统管理界面 | 中 | 配置/日志/健康检查 |
| P3.5 | E2E 测试 | 中 | 全链路测试 |

### Phase 4 未完成（生产部署）
| 编号 | 任务 | 优先级 | 说明 |
|------|------|--------|------|
| P4.1 | 一键部署脚本 | 低 | Windows/Mac/Linux |
| P4.2 | Docker 镜像 | 低 | 容器化部署 |
| P4.3 | CI/CD 完善 | 低 | GitHub Actions 全自动化 |

### Phase 5 未完成（发布）
| 编号 | 任务 | 优先级 | 说明 |
|------|------|--------|------|
| P5.1 | 版本号最终确认 | 低 | v4.0.0 |
| P5.2 | CHANGELOG 生成 | 低 | 自动生成 |
| P5.3 | GitHub Release | 低 | Release note + 附件 |

---

## 六、重要技术笔记

### 6.1 测试注意事项
- **1280 个测试全部通过**（约 162s）
- 不要用 `--timeout` 参数（pytest 不识别该参数）
- 慢测试通常是缺少 mock 导致假 PDF 在各阶段报错累积，修复方法参考 B10（补 4 个 mock）

### 6.2 MemoryPool 设计要点
- 无 psutil 时 `_current_rss_mb()` 返回 0.0，gc 不会触发（因为永远 < threshold）
- `maybe_gc()` 返回 bool 表示是否触发了 gc
- leak 检测基于连续增长计数，不是绝对内存值
- 设计目标：24h 处理 100 篇 peak < 500MB

### 6.3 VectorStore 设计要点
- 线程安全通过 double-check 模式实现（`_ensure_client` + `_ensure_collection`）
- `_FallbackEmbeddingFunction` 提供确定性 fallback（字符哈希 → 64 维向量）
- `add_documents` 自动分批（batch_size 配置）
- `close()` 不是 strict required（ChromaDB 自身有持久化），但建议调用

### 6.4 Self-RAG 设计要点
- 4 层架构：retrieval decision → relevance filtering → fact verification → usefulness check
- 每层 LLM 调用可单独启用/禁用（由 `_execute_layer()` 控制）
- Fact Verification 使用 JSON output（Structured Output / Instructor）
- 向后兼容：旧代码调用 `query()` 仍可用，返回含 `layers` 字段的 `RAGResult`

### 6.5 已知问题（不阻塞但值得注意）
- `test_format_converter.py` 中有 1 个受 pytest 8.0 `ignore:with_message` DeprecationWarning 影响（需 `import warnings; warnings.filterwarnings("default")` 绕过）
- caj2pdf CLI 依赖：需要用户在系统 PATH 中安装 caj2pdf，或通过 config 指定路径
- 无 psutil 时 MemoryPool 的 gc 自动触发和 leak 检测不生效（回退为无操作）

---

## 七、新对话启动指南

### 7.1 用户应发给新对话的第一条消息

```
继续 SmartLit V4.0 开发。之前已完成 Phase 0 GA 就绪的 12 个 P0 任务：
- Self-RAG 4层、CAJ 解析、MemoryPool、VectorStore 生产增强、Pipeline 集成
- 测试修复（1280 全通过）

请先完整阅读交接文档：
C:\Users\庸\Documents\文献解析综述库\docs\superpowers\plans\v4\2026-06-11-smartlit-phase0-ga-handoff.md

然后继续 Phase 1 或 Phase 2 的下一步任务。
```

### 7.2 新对话需要知道的关键信息

1. **工作目录：** `C:\Users\庸\Documents\文献解析综述库`
2. **分支：** `codex/phase2-compatibility`
3. **Python：** `py -3.11`
4. **测试：** `py -3.11 -m pytest tests/ -x -v`
5. **所有改动前先 git 备份，出错及时回退**
6. **提交可以直接提交，不需过问**
7. **Windows 环境，CLI 避免 emoji，注意 GBK 编码**

### 7.3 建议阅读的参考文档
- `docs/superpowers/plans/v4/2026-06-09-smartlit-4.0-master-plan.md` — V4 总方案
- `docs/superpowers/plans/v4/2026-06-09-smartlit-4.0-phase1-implementation.md` — Phase 1 实施
- `docs/superpowers/plans/v4/2026-06-09-smartlit-4.0-phase2-implementation.md` — Phase 2 实施
- `docs/superpowers/plans/v4/2026-06-09-smartlit-4.0-phase3-implementation.md` — Phase 3 实施
- `docs/superpowers/plans/v4/2026-06-09-smartlit-4.0-phase4-implementation.md` — Phase 4 实施
- `docs/superpowers/plans/2026-06-07-smartlit-phase4-deepening.md` — Phase 4 深化（含完整任务列表）

---

## 八、本次会话作者想说

1. **测试修复是最有价值的单向操作** — B10 从 48s 降到 5.3s，`test_pipeline_with_many_files` 从约 30s 降到 4.8s，两个修复加在一起让完整测试套件从频繁超时变成了稳定通过。以后类似的假 PDF 测试批量处理，记住补 `pdf_cleaner.clean` + `language_detector.detect` + `classifier.classify_with_tags` + `vector_store.add_documents` 这四个 mock 就能解决大部分超时问题。

2. **MemoryPool 是一个"隐身组件"** — 没有 psutil 时它几乎什么都不做（`_current_rss_mb()` 返回 0.0），但它的存在意义是当用户安装了 psutil 后自动生效，不需要改任何代码。这是 optional dependency 的典型模式。

3. **Phase 0 定义的是 GA 的最后一个"加固冲刺"** — 12 个 P0 任务覆盖了从内存管理到测试速度的所有生产化需求。做完后应该直接进入 Web UI 和 RAG 界面（Phase 2/3），而不是继续做更多底层增强。底层已经够强了。
