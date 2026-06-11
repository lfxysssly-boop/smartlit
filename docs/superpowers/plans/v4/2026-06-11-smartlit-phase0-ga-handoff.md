# SmartLit V4.0 Phase 0 GA 就绪 — 完整上下文交接文档

> **日期:** 2026-06-11
> **继承自:** Phase 4 深化优化实施计划 → 本次 Phase 0 GA Readiness 冲刺
> **当前分支:** `codex/phase2-compatibility`
> **版本:** `4.0.0`（`smartlit/__init__.py`）
> **测试:** 1280 passed, 0 failed（约 162s 全量运行）
> **Git 备份分支:** `backup/phase0-pre-b10-fix`
>
> **For agentic workers: 这是承上启下的完整交接文档。请先完整阅读本文档，理解整个项目的架构、数据流、代码习惯和测试模式，然后再开始实施新任务。不要重复已完成的工作。**

---

## 目录

1. [项目全景](#1-项目全景)
2. [代码架构图](#2-代码架构图)
3. [9 阶段 Pipeline 数据流详解](#3-9-阶段-pipeline-数据流详解)
4. [模块详细说明](#4-模块详细说明)
5. [数据模型与 Schema](#5-数据模型与-schema)
6. [完整配置系统](#6-完整配置系统)
7. [CLI 命令参考](#7-cli-命令参考)
8. [测试结构详解](#8-测试结构详解)
9. [本次会话完成的所有工作](#9-本次会话完成的所有工作)
10. [测试 Mock 模式与配方](#10-测试-mock-模式与配方)
11. [关键技术决策与设计原则](#11-关键技术决策与设计原则)
12. [依赖关系与模块图](#12-依赖关系与模块图)
13. [已知问题与技术债](#13-已知问题与技术债)
14. [剩余任务清单](#14-剩余任务清单)
15. [新对话启动指南](#15-新对话启动指南)

---

## 1. 项目全景

### 1.1 SmartLit 是什么

SmartLit 是一个**学术文献智能处理系统**。它扫描指定目录中的学术文献文件（PDF/CAJ/NH/KDH/DOCX 等），经过 9 阶段流水线处理后，将结构化知识提取结果写入 **Obsidian 笔记**，同时构建 **ChromaDB 向量索引** 用于后续 RAG 问答和综述生成。

### 1.2 核心链路

```
PDF 文件 → 格式转换 → 质量校验 → PDF 清洗 → 语言检测
→ PDF 解析 (MinerU) → AI 提取 (LiteLLM) → 质量评估
→ 学科分类 → Obsidian 保存 → ChromaDB 向量索引
```

### 1.3 技术栈

| 组件 | 技术 | 说明 |
|------|------|------|
| 运行时 | Python 3.11 | 3.14 不兼容 Pydantic |
| 配置 | Pydantic v2 + YAML | 多 profile 支持 + 环境变量覆盖 |
| 数据库 | SQLite | 状态跟踪，check_same_thread=False |
| 向量库 | ChromaDB >=0.5 | 语义检索，持久化存储 |
| AI 调用 | LiteLLM + Instructor | 多模型切换，结构化输出 |
| 格式转换 | caj2pdf / LibreOffice | 3 层降级策略 |
| PDF 处理 | MinerU (Cloud API) | 主要解析后端 |
| Web | FastAPI | REST API + WebSocket |
| CLI | Typer + Rich | 命令行界面 |

### 1.4 环境配置

```yaml
工作目录: C:\Users\庸\Documents\文献解析综述库
Python: py -3.11
测试: py -3.11 -m pytest tests/ -x -v
全量测试: py -3.11 -m pytest tests/ -v  # 约 162s, 1280 tests
注意: 不要用 --timeout 参数 (pytest 不识别)
```

---

## 2. 代码架构图

### 2.1 源文件全景 (`smartlit/`)

```
smartlit/
├── __init__.py              # version = "4.0.0", Python 3.14+ warning
├── __main__.py              # `python -m smartlit` 入口
├── ai_engine.py             # AI 提取引擎 (LiteLLM + Instructor + 学科检测)
├── api.py                   # FastAPI REST API (端点见第 7 章)
├── cache.py                 # AI 调用缓存 (SQLite, 永久 TTL)
├── classifier.py            # 学科分类器 (LLM / 规则 / 集成)
├── cli.py                   # 命令行界面 (Typer)
├── config.py                # 配置系统 (Pydantic v2, 20+ 配置类)
├── conversion_report.py     # 转换报告管理 (JSON 持久化)
├── db.py                    # SQLite 状态数据库 (CRUD + 迁移)
├── errors.py                # 错误码体系 (SmartLitError)
├── exporter.py              # 批量导出 (BibTeX/RIS/CSV/JSON/MD)
├── format_converter.py      # 格式转换 (CAJ/DOCX/NH/KDH → PDF, 3层降级)
├── image_converter.py       # 图片 → PDF 转换
├── import_hub.py            # 导入中心 (RIS/BibTeX/XML/CSV/ENW)
├── importers.py             # 各类导入器实现
├── language_detector.py     # 语言/OCR 检测 (PyMuPDF + langdetect)
├── llm_utils.py             # 共享 LLM 调用工具 (fallback 链)
├── markdown_converter.py    # MinerU 统一转换器 (5 种后端)
├── memory_pool.py           # [NEW] 内存管理 (gc 自动触发 + leak 检测)
├── model_fallback.py        # 模型降级链
├── models.py                # 数据模型 (Pydantic)
├── obsidian_output.py       # Obsidian 笔记输出 (Jinja2, Dataview)
├── pdf_cleaner.py           # PDF 清洗 (密码/旋转/水印裁剪)
├── pdf_processor.py         # PDF 处理 (代理到 MarkdownConverter)
├── pipeline.py              # 流水线编排 (核心编排器)
├── pipeline_controller.py   # 流水线控制器 (暂停/停止/状态)
├── prompt_generator.py      # 提示词生成器 (AI 生成)
├── prompt_manager.py        # 提示词模板管理器 (15 个 YAML)
├── prompt_optimizer.py      # 提示词优化 (Token 裁剪)
├── quality.py               # 质量评估器 (评分 0-100)
├── quality_validator.py     # 质量验证器 (PDF 有效性)
├── rag_engine.py            # [增强] 4 层 Self-RAG
├── scanner.py               # 文件扫描器 (递归 + 过滤)
├── scheduler.py             # 定时调度器 (APScheduler)
├── structured_output.py     # 结构化文档输出
├── synthesis_engine.py      # 综述生成引擎
├── vector_store.py          # [增强] ChromaDB 封装 (线程安全)
├── watcher.py               # 文件监控 (watchdog)
├── zotero_connector.py      # Zotero 对接
└── utils/
    ├── __init__.py
    ├── hashing.py            # SHA256, file_id 生成
    ├── logger.py             # 日志配置
    └── validators.py         # 引用格式验证
```

### 2.2 测试文件全景 (`tests/`)

```
tests/
├── conftest.py                         # 共享 fixtures (目前为空)
├── fixtures/
│   └── sample_mineru_output.json
├── test_e2e_scenarios.py               # [重要] B 系列端到端场景测试
├── test_integration.py                 # 集成测试 + 压力测试
├── test_rag_engine.py                  # RAG 引擎测试
├── test_vector_store.py                # VectorStore 测试
├── test_memory_pool.py                 # [不存在] MemoryPool 尚无测试
├── test_pipeline.py                    # 基础 pipeline 测试
├── test_task26_batch.py                # [重要] 批量处理测试 (含 gc 验证)
├── test_ai_engine.py / test_cache.py   # AI 引擎 + 缓存测试
├── test_classifier.py                  # 分类器测试
├── test_language_detector.py           # 语言检测测试
├── test_format_converter.py            # 格式转换测试 (34 tests)
├── test_markdown_converter.py          # MinerU 转换器测试
├── test_pdf_cleaner.py / test_pdf_processor.py
├── test_obsidian_output.py / test_obsidian_enhanced.py
├── test_api.py / test_api_complete.py  # API 测试
├── test_config.py / test_config_levels.py
├── test_db.py
├── test_exporter.py
├── test_scanner.py
├── test_zotero_connector.py
├── test_import_hub.py / test_importers.py
├── test_scheduler.py / test_sync.py
├── test_watcher.py
├── test_prompt_manager.py / test_prompt_generator.py
├── test_model_fallback.py
├── test_quality.py / test_quality_validator.py
├── test_synthesis_engine.py
├── test_structured_output.py
├── # Phase 2.1 扩展
├── test_format_converter_phase22.py
├── test_pdf_cleaner_phase21.py / test_watermark_levels.py
├── test_phase21_config.py / test_backend_limits.py
├── # Phase 3 扩展
├── test_markdown_converter_phase3.py
├── test_mineru_enhanced.py
├── test_task17_concurrent.py / test_task18_recovery.py
├── test_phase3_api.py / test_phase3_extras.py
├── # Phase 4 扩展
├── test_phase4_config.py / test_phase4_integration.py
├── test_task24_prompt_integration.py
├── test_task25_quality.py
├── test_task26_batch.py / test_task27_errors.py
├── test_task28_config.py / test_task29_api.py
├── test_classification_v2.py / test_batch_classify.py
├── test_discipline_alignment.py
├── test_feishu_e2e.py / test_feishu_sync.py
├── test_full_acceptance.py
├── test_fuzzy_threshold.py
├── test_image_converter.py
├── test_input_format.py
├── test_integration_e2e.py / test_integration_phase5.py
├── test_obsidian_graph.py / test_obsidian_incremental.py
├── test_pipeline_controller.py
├── test_prompt_optimizer.py / test_prompt_sources.py
├── test_quality_suggestions.py
├── test_resource_usage.py
├── test_structured_output.py
├── test_sync.py / test_synthesis_engine.py
├── test_collect_command.py / test_cli_enhanced.py
├── test_comprehensive_phase3.py
├── test_conversion_report.py
├── test_hybrid_strategy.py
├── test_import_guides.py / test_import_hub_enhanced.py
└── test_wd_vip_labels.py
```

---

## 3. 9 阶段 Pipeline 数据流详解

### 3.1 完整流程 (`pipeline.py` 中 `_process_single` 方法)

```
Stage 1: 格式转换 (format_converter.convert)
   输入: .caj/.nh/.kdh/.docx/.wd/.vip → 输出: .pdf
   3 层降级: Tier1 原生库 → Tier2 LibreOffice → Tier3 Stub PDF
   仅非 PDF 文件执行此阶段

Stage 2: 质量验证 (quality_validator.validate)
   检查: 页数/文件大小/文本可提取性/可打印字符比例
   仅转换后的文件执行

Stage 3: PDF 清洗 (pdf_cleaner.clean)
   操作: 密码移除 → 旋转校正 → 水印裁剪 → 空白页移除 → 去元数据
   成功后 replace pdf_path, 失败则继续用原文件

Stage 4: 语言/OCR 检测 (language_detector.detect)
   输出: DetectionResult(language, needs_ocr, confidence, chars_per_page)
   自动设置 pdf_processor 的 language 和 enable_ocr

Stage 5: PDF 解析 (pdf_processor.process)
   后端: MinerU Cloud API (cloud_agent / cloud_v4)
       → local_cli (magic-pdf) / local_python
       → markitdown (Office 文件)
   输出: ParseResult(content, raw_path, metadata)

Stage 5.5: 结构化输出 (可选)
   自动为 auto_enable_backends 保存 structure.json

Stage 6: AI 提取 (ai_engine.extract)
   输入: parse_result.content
   输出: ExtractedKnowledge (结构化知识)
   支持: 4 种 prompt_source (file/ai_generated/custom/hybrid)
   学科检测: detect_discipline() 从文件名/标题自动选择模板

Stage 7: 质量评估 (quality_assessor.assess)
   评分: 0-100, 基于关键发现数/摘要长度/引用格式等
   score < threshold → needs_review = True

Stage 8: 学科分类 (classifier.classify_with_tags)
   方法: LLM / 规则 / 集成 (ensemble)
   输出: ClassificationResult(category, confidence, method, research_tags, archive_folder)

Stage 9: Obsidian 保存 (obsidian_writer.write)
   输出: .md 文件 (frontmatter + 正文)
   字段: type, status, source_file, quality_score, category, research_tags 等

Stage 10: 向量索引 (vector_store.add_documents) [增量]
   文档内容: title + authors + year + doi + category + research_tags
```

### 3.2 Pipeline 类初始化时创建的子组件

```python
Pipeline.__init__ 中创建的组件:
├── self.db = Database(db_path)
├── self.scanner = DocumentScanner(extensions, ignore_patterns)
├── self.pdf_processor = PDFProcessor(output_dir, backend, api_token, ...)
├── self.language_detector = LanguageDetector(config)
├── self.prompt_manager = PromptManager(template_dir)
├── self.ai_engine = AIEngine(model, api_base, api_key_env, temperature, ...)
├── self.obsidian_writer = ObsidianWriter(vault_path, output_folder, ...)
├── self.classifier = DocumentClassifier(config, model, api_base, api_key_env)
├── self.sync_manager = SyncManager(self.config)
├── self.format_converter = FormatConverter(config)
├── self.quality_validator = QualityValidator(config)
├── self.quality_assessor = QualityAssessor()
├── self.pdf_cleaner = PDFCleaner(config)
├── self.image_converter = ImageConverter(config)
├── self.report_manager = ConversionReportManager(output_dir)
├── self.vector_store = VectorStore(store_path, collection_name, batch_size)
├── self.memory_pool = MemoryPool(memory_limit_mb)
└── self.progress = {...}  # 进度跟踪 dict
```

### 3.3 Pipeline 三种运行模式

| 模式 | 触发方式 | 行为 |
|------|----------|------|
| 正常模式 | `run()` | 扫描目录 → dedup → 注册新文件 → 批量处理 |
| 恢复模式 | `run(resume=True)` | 从 DB 读取 pending 记录继续处理 |
| 重试模式 | `run(retry_failed=True)` | 从 DB 读取 failed 记录重试 |

### 3.4 Pipeline 返回值

```python
result = {
    "scanned": int,           # 扫描到的文件总数
    "new_files": int,         # 新注册的文件数
    "skipped_duplicates": int, # 跳过的重复文件
    "skipped_completed": int, # 跳过的已完成文件
    "retried_failed": int,    # 重试的失败文件
    "processed": int,         # 成功处理数
    "failed": int,            # 失败数
    "notes_generated": int,   # 生成笔记数
    "batches_processed": int, # 已处理批次
    "converted": int,         # 格式转换数
    "validation_failed": int, # 验证失败数
    "cleaning_performed": int,# 清洗数
    "password_removed": int,  # 密码移除数
    "needs_manual": int,      # 需人工处理数
    "classified": int,        # 已分类数
    "classification_failed": int,# 分类失败数
    "synced": int,            # 已同步数
    "sync_failed": int,       # 同步失败数
    "memory": {               # [P0-4 新增] 内存统计
        "baseline_mb": float,
        "peak_mb": float,
        "current_mb": float,
        "batches_tracked": int,
        "gc_collections_triggered": int,
        "leak_detected": bool,
        "leak_warnings": list,
    },
}
```

---

## 4. 模块详细说明

### 4.1 核心模块

#### `pipeline.py` — 流水线编排器
- **类**: `Pipeline`
- **关键方法**: `run()`, `_process_single()`, `_process_concurrent()`, `_process_with_batches()`
- **控制流**: `run()` → 扫描 → dedup → 分批 → `_process_batches()` → 每批调 `_process_concurrent()` → 每记录调 `_process_single()`
- **并发**: `ThreadPoolExecutor(max_workers=self.max_concurrent)`，默认 5
- **批次**: `batch_size` 参数控制，0 表示不分批
- **MemoryPool 集成**: 每批开始前 `record_baseline()`，每批后 `maybe_gc()` + `record_batch()`
- **VectorStore 集成**: pipeline 结束时 `vector_store.close()`
- **注意**: `_process_single` 内部 `create_report` 传入 `original_path=record.original_path`，该字段是 `Path` 类型所以在 `to_dict()` 时导致 `json.dump` 出错。修复方案为 `conversion_report.py` 中 `json.dump(default=str)`

#### `config.py` — 配置系统
- **根配置类**: `SmartLitConfig` (20+ 子配置类)
- **加载方式**: `load_config("config.default.yaml", profile="dev")` → YAML → Pydantic validation
- **环境变量覆盖**: `SMARTLIT_AI_MODEL`, `SMARTLIT_DB_PATH` 等 30+ 变量
- **配置分层**: `get_config_level("basic")` / `"advanced"` / `"expert"`
- **验证**: `validate_config(config)` 检查端口/温度/路径等

#### `db.py` — SQLite 数据库
- **类**: `Database`
- **特性**: `check_same_thread=False`, WAL 模式, 自动迁移 (ALTER TABLE ADD COLUMN)
- **表**: `records` (file_id PK, file_hash UNIQUE, status INDEX)
- **关键方法**: `upsert_record()`, `get_record()`, `get_pending_records()`, `get_failed_records()`, `get_records_by_status()`, `get_all_records()`, `get_status_counts()`, `update_status()`, `exists_by_hash()`

#### `ai_engine.py` — AI 提取引擎
- **类**: `AIEngine`
- **关键方法**: `extract(content, granularity, file_id, file_path, title, authors, year, ...)` → `ExtractedKnowledge`
- **Prompt 来源** (4 种): `file`(模板文件), `ai_generated`(AI生成), `custom`(自定义), `hybrid`(混合)
- **学科检测**: `detect_discipline(file_path, title, metadata)` → 模板名或 None
- **粒度控制**: `minimal`(摘要+结论, ≤2000字), `standard`(摘要+方法+结论, ≤5000字), `full_text`(全文)
- **缓存**: `AICache` (SQLite, key=file_id+model+prompt_hash+granularity)
- **引用验证**: AI 输出中的 citations 与 source_citations 交叉验证

#### `pipeline.py` 中各子组件的调用链
```
_process_single 中各阶段调用的子组件方法:

Stage 1: format_converter.convert(pdf_path) → Path | None
Stage 2: quality_validator.validate(pdf_path) → ValidationReport
Stage 3: pdf_cleaner.clean(pdf_path) → Path | None
Stage 4: language_detector.detect(pdf_path) → DetectionResult
Stage 5: pdf_processor.process(str(pdf_path)) → ParseResult | None
Stage 6: ai_engine.extract(content, granularity, ...) → ExtractedKnowledge | None
Stage 7: quality_assessor.assess(knowledge) → QualityReport
Stage 8: classifier.classify_with_tags(title, authors, year, abstract, keywords)
         → ClassificationResult
Stage 9: obsidian_writer.write(knowledge, original_path, quality_score, ...)
         → Path (note_path)
Stage 10: vector_store.add_documents(ids, documents, metadatas) → int
```

### 4.2 Phase 0 新增/增强模块

#### `memory_pool.py` (全新 218 行) — 内存池管理
- **类**: `MemoryPool`
- **构造参数**:
  - `memory_limit_mb=500` — 硬限制，超出则 warn
  - `gc_threshold_mb=400` — gc 触发阈值（取 min(400, memory_limit_mb)）
  - `gc_threshold_ratio=0.8` — 备选阈值（memory_limit_mb 的 80%）
  - `consecutive_growth_limit=3` — 连续增长 leak 告警阈值
- **方法**:
  - `record_baseline()` — 记录初始内存作为 baseline
  - `maybe_gc()` → bool — 超阈值时 `gc.collect()`，超 90% 时 preemptive gc
  - `record_batch()` → MemoryStats — 批处理后记录，含 leak 检测
  - `stats` 属性 → MemoryStats 对象
- **内部**:
  - `_current_rss_mb()` → float — psutil.Process().memory_info().rss / MB，无 psutil 返回 0.0
  - `_snapshot()` → MemorySnapshot(rss_mb, timestamp, gc_objects)
- **leak 检测逻辑**: 连续 N 批内存增长 → `_consecutive_growth >= consecutive_growth_limit` → warning 日志
- **重要**: 无 psutil 时 `_current_rss_mb()` = 0.0，gc 永远不触发（因为 0.0 < gc_baseline_mb）
- **无测试文件**: `tests/test_memory_pool.py` 不存在，需要创建

#### `vector_store.py` (P0-8/P0-11 增强) — ChromaDB 封装
- **类**: `VectorStore`
- **增强内容**:
  - **线程安全**: `threading.Lock` 保护 double-check 懒初始化
  - **批量操作**: `_batch_size` 从 config 读取（默认 100，max 500）
  - **性能追踪**: `_PerfStats` 类追踪 query_count/avg_query_ms/peak_documents
  - **优雅关闭**: `close()` 清空引用
  - **重置**: `reset()` 删除数据目录 + 重置 PerfStats
- **方法**: `add_documents()` → int, `query()` → list[dict], `delete()` → int, `count()` → int, `status()` → IndexStatus, `rebuild_from_records()` → int, `reset()` → bool, `close()`

#### `rag_engine.py` (P0-1 增强) — 4 层 Self-RAG
- **类**: `RAGEngine`
- **4 层架构**:
  - **Layer 1**: `_retrieval_decision()` — 关键词匹配判断是否需要检索（无需 LLM）
    - 学术关键词中英文各 ~30 个，匹配比例 >15% 或 >=2 个 → retrieve
    - 短问题 (<=3 词) → retrieve 但低 confidence
  - **Layer 2**: `_filter_relevant()` — 按 distance threshold (<0.85) 过滤 ChromaDB 结果
  - **Layer 3**: `_verify_facts()` — LLM JSON 输出验证 (verified/hallucination_count/issues)
    - JSON regex 解析 fallback：`re.search(r"\{.*\}", result_text, re.DOTALL)`
  - **Layer 4**: `_check_usefulness()` — 启发式检查（长度/关键词重叠/引用数/无信息标记）
  - **Combined confidence**: 加权平均 (retrieval 0.15 + citation 0.30 + fact 0.35 + usefulness 0.20)
- **方法**: `query(question, scope, top_k, include_sources, language)` → dict query_id/answer/confidence/layers/sources/model/tokens_used
- **LLM 调用**: 通过 `llm_utils.call_llm()`（共享工具，含 model_fallback）

#### `format_converter.py` (P0-2 增强) — CAJ 解析
- `_convert_caj_native()`: 尝试 caj2pdf CLI subprocess (120s timeout)
  - `_find_caj2pdf()`: 先查 config `caj2pdf_path` → 再查 PATH `caj2pdf`
  - 失败降级到 Tier 2 (LibreOffice) 和 Tier 3 (Stub PDF)
- `ConverterConfig.caj2pdf_path` 可在 yaml 中配置

#### `conversion_report.py` (P0-6 修复)
- `save_report()`: `json.dump(..., default=str)` 解决 WindowsPath 序列化
- `save_summary()`: 同上

---

## 5. 数据模型与 Schema

### 5.1 `models.py` — Pydantic 数据模型

```python
class ProcessingStatus(str, Enum):
    PENDING | SCANNING | PARSING | EXTRACTING | SAVING | COMPLETED | FAILED | SKIPPED

class Granularity(str, Enum):
    MINIMAL | FULL_TEXT | STANDARD

class LiteratureRecord(BaseModel):
    file_id: str                    # SHA256 前 12 位
    original_path: Path             # 注意：这是 Path 对象！
    file_hash: str                  # 文件 SHA256
    title: Optional[str]
    authors: list[str] = []
    year: Optional[int]
    doi: Optional[str]
    status: ProcessingStatus = PENDING
    mineru_output_path: Optional[Path]
    ai_output_path: Optional[Path]
    obsidian_note_path: Optional[Path]
    category: Optional[str]         # Phase 4
    classification_confidence: Optional[float]
    classification_method: Optional[str]
    last_stage: Optional[str]
    quality_score: Optional[int]    # Phase 1
    quality_issues: list[str] = []
    needs_review: bool = False
    research_tags: list[str] = []   # Phase 3 T3.1
    archive_folder: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime
```

### 5.2 `prompts/extraction_schemas.py` — ExtractedKnowledge

```python
class ExtractedKnowledge(BaseModel):
    title: str
    authors: list[str]
    year: Optional[int]
    doi: Optional[str]
    abstract_zh: Optional[str]
    keywords: list[str]
    key_findings: list[KeyFinding]  # KeyFinding(finding, citations, confidence)
    methodology: Optional[str]
    limitations: Optional[str]
    research_gaps: Optional[str]
    citation_count: Optional[int]
    contribution: Optional[str]
```

### 5.3 其他关键 Dataclass

```python
# language_detector.py
@dataclass
class DetectionResult:
    language: str                    # "ch", "en", "ch+en", default
    needs_ocr: bool
    confidence: float
    chars_per_page: float
    printable_ratio: float
    details: dict = field(default_factory=dict)

# classifier.py
@dataclass
class ClassificationResult:
    category: str                    # 13+1 种: philosophy/economics/law/.../other
    confidence: float
    method: str                      # "llm", "rule", "ensemble"
    details: str = ""
    research_tags: list = None       # 研究方向标签（多标签）
    archive_folder: str = ""         # 用户归档路径

# vector_store.py
@dataclass
class IndexStatus:
    enabled: bool
    available: bool
    path: str
    collection: str
    count: int
    import_error: str | None = None
    avg_query_ms: float = 0.0
    total_documents: int = 0

# memory_pool.py
@dataclass
class MemorySnapshot:
    rss_mb: float
    timestamp: float
    gc_objects: int

@dataclass
class MemoryStats:
    baseline_mb: float = 0.0
    peak_mb: float = 0.0
    current_mb: float = 0.0
    batches_tracked: int = 0
    gc_collections_triggered: int = 0
    leak_detected: bool = False
    leak_warnings: list[str] = field(default_factory=list)
```

---

## 6. 完整配置系统

### 6.1 配置类层次

```
SmartLitConfig
├── scan: ScanConfig
│   ├── scan_dir, file_extensions, ignore_patterns, watch_mode
├── ai: AIConfig
│   ├── model, api_base, api_key_env, default_granularity
│   ├── max_retries, timeout_seconds, max_concurrent, temperature
│   ├── cache_enabled, default_template, input_format
│   ├── prompt_source, custom_prompt_path, prompt_hybrid_mode
├── mineru: MinerUConfig
│   ├── enabled, backend(5种), output_format
│   ├── api_token, api_token_env, api_base_url, model_version
│   ├── max_pages, max_file_size_mb, auto_fallback
│   ├── get_effective_limits() → (pages, size_mb)
├── obsidian: ObsidianConfig
│   ├── vault_path, output_folder, link_style
│   ├── template_dir, update_existing
│   ├── generate_*_pages, *folder
├── database: DatabaseConfig (path)
├── logging: LoggingConfig (level, file, format)
├── cleaner: CleanerConfig (watermark_level, rotation_correction, ...)
├── converter: ConverterConfig (libreoffice_path, caj2pdf_path, ...)
├── validation: ValidationConfig
├── report: ReportConfig
├── image_converter: ImageConverterConfig
├── import_hub: ImportHubConfig
├── language_detector: LanguageDetectorConfig
├── structured_output: StructuredOutputConfig
├── zotero: ZoteroConfig
├── api: APIConfig (host, port, auth_token)
├── scheduler: SchedulerConfig
├── classifier: ClassifierConfig (categories, fuzzy_similarity_threshold)
├── notion_sync: NotionSyncConfig
├── webhook: WebhookConfig
├── vector_store: VectorStoreConfig (path, collection, batch_size)
├── feishu_sync: FeishuSyncConfig
├── model_fallback: ModelFallbackConfig
└── prompt_optimization: PromptOptimizationConfig
```

### 6.2 环境变量覆盖

```python
# config.py _ENV_MAP — 30+ 条映射
SMARTLIT_AI_MODEL       → ai.model
SMARTLIT_AI_API_BASE    → ai.api_base
SMARTLIT_DB_PATH        → database.path
SMARTLIT_LOG_LEVEL      → logging.level
SMARTLIT_VAULT_PATH     → obsidian.vault_path
SMARTLIT_API_HOST       → api.host
SMARTLIT_API_PORT       → api.port
SMARTLIT_API_TOKEN      → api.auth_token
SMARTLIT_MINERU_BACKEND → mineru.backend
SMARTLIT_SCAN_DIR       → scan.scan_dir
... 等
```

### 6.3 验证规则

`validate_config()` 检查: API 端口范围、AI temperature 范围、max_concurrent >= 1、max_retries >= 0、confidence_threshold 0-1、scan_dir 存在、scheduler 参数有效、webhook URL 格式等。

---

## 7. CLI 命令参考

| 命令 | 说明 |
|------|------|
| `smartlit run` | 运行 pipeline |
| `smartlit run --resume` | 恢复模式 |
| `smartlit run --retry-failed` | 重试失败 |
| `smartlit status` | 处理状态 |
| `smartlit init` | 初始化配置 |
| `smartlit check` | 环境检查 |
| `smartlit stats` | 详细统计 |
| `smartlit clean` | 清理临时文件 |
| `smartlit config show` | 显示配置 |
| `smartlit config validate` | 验证配置 |
| `smartlit watch` | 启动文件监控 |
| `smartlit watch --stop` | 停止文件监控 |
| `smartlit export --format bibtex --output refs.bib` | 导出 |
| `smartlit report --output report.md` | 生成报告 |
| `smartlit prompts list` | 列出提示词模板 |
| `smartlit prompts --template <name>` | 显示特定模板 |
| `smartlit import file <path>` | 导入单个文件 |
| `smartlit import dir` | 扫描导入目录 |
| `smartlit import guide <name>` | 显示导入指南 |
| `smartlit index rebuild` | [计划中] 重建向量索引 |

---

## 8. 测试结构详解

### 8.1 B 系列端到端场景测试 (`test_e2e_scenarios.py`)

| 编号 | 测试 | 说明 |
|------|------|------|
| B01 | 基础单 PDF 处理 | 最小 E2E 链路 |
| B02-A | 异常: 空文本 | PDF 无内容 |
| B02-B | 异常: AI 超时 | 模拟 LLM 超时 |
| B02-C | 异常: PDF 解析失败 | MinerU 返回 None |
| B02-D | 异常: 文件无权限 | PermissionError |
| B03 | 增量处理 | 第二次运行只处理新文件 |
| B04 | 恢复模式 | pipeline 中断后 resum |
| B05 | 并发处理 | 多文件并发验证 |
| B06 | Obsidian 输出正确性 | 验证 frontmatter/内容/链接格式 |
| B07 | 批量分类准确性 | 5 文件批量分类 |
| B08 | 混合格式批次 | PDF + DOCX 混合 |
| B09 | 空目录扫描 | 无文件时输出 0 |
| **B10** | **大批次内存稳定** | **50 文件 + batch_size=10，验证 gc / 内存** |

**B10 测试结构关键**:
```python
def test_b10_large_batch_memory_stable(self, tmp_path):
    cfg = _e2e_config(tmp_path)
    for i in range(50):
        _seed_papers(tmp_path, [f"batch_{i:03d}.pdf"])
    pipe = Pipeline(config=cfg, batch_size=10)

    from smartlit.language_detector import DetectionResult
    from smartlit.classifier import ClassificationResult

    with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
         patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
         patch.object(pipe.obsidian_writer, "write", return_value=tmp_path / "vault" / "out.md"), \
         patch.object(pipe.pdf_cleaner, "clean", return_value=None), \
         patch.object(pipe.language_detector, "detect", return_value=DetectionResult(...)), \
         patch.object(pipe.classifier, "classify_with_tags", return_value=ClassificationResult(...)), \
         patch.object(pipe.vector_store, "add_documents", return_value=0):
        stats = pipe.run()
```

**核心 mock 配方（完整 7 个 mock）**:
```python
# 必须全部 mock 才能避免假 PDF 在各阶段报错
patch.object(pipe.pdf_processor, "process", ...)     # Stage 5
patch.object(pipe.ai_engine, "extract", ...)          # Stage 6
patch.object(pipe.obsidian_writer, "write", ...)      # Stage 9
patch.object(pipe.pdf_cleaner, "clean", ...)          # Stage 3
patch.object(pipe.language_detector, "detect", ...)   # Stage 4
patch.object(pipe.classifier, "classify_with_tags", ...)  # Stage 8
patch.object(pipe.vector_store, "add_documents", ...) # Stage 10
```

**不 mock 的后果**: 假 PDF (`%PDF-1.4 fake content`) 会触发 PyMuPDF/pikepdf 大量解析异常（trailer 未找到、stream 意外结束等）。每个文件 × 各阶段 = 大量异常开销。50 文件时 48s，mock 后 5.3s。

### 8.2 测试数据生成辅助函数 (`test_e2e_scenarios.py`)

```python
def _e2e_config(tmp_path) -> SmartLitConfig:
    """生成 E2E 测试配置，所有路径指向 tmp_path"""
    cfg = SmartLitConfig()
    (tmp_path / "papers").mkdir()
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.database.path = str(tmp_path / "smartlit.db")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    cfg.converter.output_dir = str(tmp_path / "converted")
    cfg.report.output_dir = str(tmp_path / "reports")
    cfg.cleaner.output_dir = str(tmp_path / "cleaned")
    cfg.vector_store.path = str(tmp_path / "chroma")
    cfg.mineru.backend = "markitdown"
    cfg.mineru.memory_limit_mb = 64  # 测试用低内存
    return cfg

def _seed_papers(tmp_path, filenames: list[str]):
    for name in filenames:
        (tmp_path / "papers" / name).write_bytes(b"%PDF-1.4 fake content")

def _make_parse_result() -> ParseResult:
    return ParseResult(
        content="Test content for extraction. " * 20,
        raw_path=Path("/tmp/fake_raw.md"),
        metadata={"pages": 3, "format": "pdf"},
    )

def _make_knowledge(title="Test Paper") -> ExtractedKnowledge:
    return ExtractedKnowledge(
        title=title, authors=["Test Author"], year=2026, doi="10.1234/test",
        abstract_zh="测试摘要", keywords=["test"],
        key_findings=[KeyFinding(finding="Test finding", citations=[1], confidence=0.95)],
        methodology="Test methodology", limitations="None",
        research_gaps="None", citation_count=10, contribution="Test contribution",
    )
```

### 8.3 Integration 测试 (`test_integration.py`)

同样的问题：`test_pipeline_with_many_files`（30 文件）需要同样的 7 mock 配方。已修复（30s → 4.8s）。

### 8.4 Task 26 批量测试 (`test_task26_batch.py`)

`test_gc_collect_called_between_batches`: 验证每批次后调用 `memory_pool.maybe_gc()`，patch 方式:
```python
# 旧: patch("smartlit.pipeline.gc.collect")
# 新 (MemoryPool 后):
with patch.object(pipeline.memory_pool, "maybe_gc") as mock_gc:
    pipeline._process_with_batches(records, stats)
assert mock_gc.call_count == 3
```

### 8.5 conftest.py

当前是空的（只有 `# Shared test fixtures for SmartLit` 注释）。各种测试通过 `tmp_path` fixture 各自创建隔离配置。

---

## 9. 本次会话完成的所有工作

### 9.1 背景: 从 Phase 4 深化到 Phase 0 GA Readiness

本会话从 Phase 4 深化优化的交接文档出发，执行了 **Phase 0 GA Readiness** 冲刺 — 这是 SmartLit V4.0 发布前的"加固冲刺"，包含 12 个 P0 任务。

### 9.2 P0 任务完成状态 (12/12)

#### ✅ 本次会话前已完成的 5 个 P0 任务

| P0 编号 | 任务 | 涉及文件 | 核心变更 |
|---------|------|----------|----------|
| P0-1 | Self-RAG 3→4 层 | `rag_engine.py` | 新增 retrieval decision + relevance filtering + fact verification + usefulness check 四层架构，combined confidence 加权评分 |
| P0-2 | CAJ 解析支持 | `format_converter.py`, `config.py` | caj2pdf CLI 集成（subprocess 120s timeout），失败降级到 Tier 2/3 |
| P0-3 | Config 生产优化 | `config.py` | 新增 `ConverterConfig.caj2pdf_path`, `VectorStoreConfig.batch_size(100)/max_batch_size(500)` |
| P0-6 | ConversionReport 修复 | `conversion_report.py` | WindowsPath → JSON 序列化修复（`json.dump(default=str)`），两个位置 |
| P0-8 | VectorStore 生产增强 | `vector_store.py` | 线程安全懒初始化（threading.Lock double-check）、批量操作（batch_size 配置）、优雅关闭（close()）、重置（reset()） |

#### ✅ 本次会话新完成的 7 个 P0 任务

| P0 编号 | 任务 | 涉及文件 | 核心变更 |
|---------|------|----------|----------|
| P0-4 | MemoryPool 实现 | `memory_pool.py` (新 218 行) | `MemoryPool` 类：record_baseline / maybe_gc / record_batch，psutil 跨平台 RSS，连续增长 leak 检测 |
| P0-5 | Pipeline 集成 MemoryPool | `pipeline.py` | 用 `memory_pool.record_baseline()` / `maybe_gc()` / `record_batch()` 替代裸 `gc.collect()`，移除 `import gc` |
| P0-7 | VectorStore pipeline 集成 | `pipeline.py` | pipeline 结束时 `vector_store.close()`，run result 含 memory stats |
| P0-9 | Self-RAG API 兼容性 | `rag_engine.py` | 向后兼容：旧 `query()` 签名不变，返回新增 `layers` 字段 |
| P0-10 | 测试 B10 修复 | `test_e2e_scenarios.py` | B10 (50 文件) 补 4 个 mock（pdf_cleaner / language_detector / classifier / vector_store），48s → 5.3s |
| P0-11 | ChromaDB 性能追踪 | `vector_store.py` | `_PerfStats` 类：query_count / total_query_ms / avg_query_ms / add_count / peak_documents |
| P0-12 | 24h 稳定目标 | `memory_pool.py` | 500MB 硬限制 + 400MB gc 阈值 + 连续增长 leak 告警 |

### 9.3 额外修复的测试

| 测试文件 | 问题 | 修复 |
|----------|------|------|
| `test_e2e_scenarios.py::B10` | 50 假 PDF 未 mock，各阶段异常堆叠 → 48s 超时 | 补 4 个 mock → 5.3s |
| `test_integration.py::test_pipeline_with_many_files` | 30 文件同样问题 → ~30s | 同配方补 4 mock + 2 import → 4.8s |
| `test_task26_batch.py::test_gc_collect_called_between_batches` | patch `pipeline.gc.collect` 但 gc import 已移除 → AttributeError | 改为 patch `memory_pool.maybe_gc` |

### 9.4 提交记录

```
9b48f38 docs: Phase 0 GA handoff document for conversation continuation
6fface7 fix: mock pipeline stages in tests to prevent timeout failures
4a120da feat: Phase 0 GA readiness — Self-RAG, MemoryPool, CAJ parser, ChromaDB prod config
```

---

## 10. 测试 Mock 模式与配方

### 10.1 完整 7-mock 配方（E2E 批量测试）

```python
from smartlit.language_detector import DetectionResult
from smartlit.classifier import ClassificationResult

with \
  patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
  patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
  patch.object(pipe.obsidian_writer, "write", return_value=tmp_path / "vault" / "out.md"), \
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

### 10.2 最小 3-mock 配方（简单功能测试）

当测试不需要涉及 PDF 处理/AI/输出时，只需:
```python
patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result())
patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge())
patch.object(pipe.obsidian_writer, "write", return_value=tmp_path / "vault" / "out.md")
```

### 10.3 RAG Engine 测试配方

```python
from unittest.mock import MagicMock, patch
mock_store = MagicMock(spec=VectorStore)
mock_store.query.return_value = [
    {"id": "doc1", "document": "...", "metadata": {"title": "..."}, "distance": 0.3},
]

engine = RAGEngine(vector_store=mock_store)
result = engine.query("test question")
assert result["confidence"] > 0
```

### 10.4 MemoryPool 测试配方（注意无 psutil 时的行为）

```python
pool = MemoryPool(memory_limit_mb=500)

# 无 psutil 时 _current_rss_mb() = 0.0
assert pool._current_rss_mb() == 0.0
assert pool.maybe_gc() == False  # 0.0 < 400, 永不触发

# 测试 leak 检测：mock _current_rss_mb
with patch.object(pool, "_current_rss_mb", return_value=100.0):
    pool.record_baseline()
    pool.record_batch()  # 第一次
    pool.record_batch()  # 第二次
    pool.record_batch()  # 第三次 → leak_detected = True
    assert pool.stats.leak_detected
```

### 10.5 VectorStore 测试配方

```python
store = VectorStore(store_path=str(tmp_path / "chroma"), collection_name="unit")
store.add_documents(ids=["a"], documents=["test"], metadatas=[{"k": "v"}])
assert store.count() == 1
results = store.query("test", top_k=1)
assert len(results) >= 1
store.close()
```

---

## 11. 关键技术决策与设计原则

### 11.1 不要更改的决策

1. **MinerU 用 Cloud API** — Agent API 免 token（10MB/20页，超限自动分块），v4 API 需 token（200MB/200页）
2. **Python 3.11** — 用 `py -3.11` 运行，3.14 不兼容 Pydantic
3. **所有外部 API 调用必须 mock** — litellm, instructor, chromadb 等
4. **Windows 环境** — CLI 避免 emoji，注意 GBK 编码，PowerShell 用 `;` 不用 `&&`
5. **Optional imports** — litellm, instructor, pypdf, watchdog, markitdown, magic_pdf, fastapi, jinja2, rich, typer, chromadb, psutil 全是可选依赖，导入时 try/except
6. **SQLite check_same_thread=False** — 支持 ThreadPoolExecutor 并发访问
7. **Pipeline.db 默认路径** — 优先使用 `config.database.path`
8. **只读不写** — 所有操作在副本上进行，源文件永不变
9. **质量优先于速度** — 宁慢勿丢数据、勿乱格式、勿生幻觉

### 11.2 代码模式

#### Optional import 模式
```python
try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False
```
所有外部依赖都要这样处理。

#### 线程安全懒初始化 (VectorStore 模式)
```python
def _ensure_client(self) -> None:
    if self._client is not None:
        return
    with self._lock:
        if self._client is not None:  # double-check
            return
        self._client = ...
```

#### Pipeline 子组件命名
Pipeline 的所有子组件都是 `self.<name>` 形式，因此在测试中可以通过 `patch.object(pipe.<name>, "<method>")` 直接 mock：
- `self.db`, `self.scanner`, `self.pdf_processor`, `self.language_detector`
- `self.ai_engine`, `self.obsidian_writer`, `self.classifier`
- `self.format_converter`, `self.quality_validator`, `self.pdf_cleaner`
- `self.vector_store`, `self.memory_pool`

#### Config 路径处理
所有 config 中的路径字段用 `str` 类型（不是 Path），在代码中调用时用 `Path(str_value)` 转换。

---

## 12. 依赖关系与模块图

### 12.1 模块依赖关系

```
pipeline.py 依赖:
├── ai_engine.py → prompts/extraction_schemas.py, cache.py, prompt_manager.py, llm_utils.py
├── config.py → Pydantic v2, yaml
├── db.py → models.py
├── format_converter.py → config.py, conversion_report.py
├── language_detector.py → config.py
├── models.py → Pydantic v2
├── obsidian_output.py → prompts/extraction_schemas.py
├── pdf_cleaner.py → config.py
├── pdf_processor.py → markdown_converter.py
├── quality.py → prompts/extraction_schemas.py
├── quality_validator.py → config.py
├── scanner.py
├── classifier.py → config.py, ai_engine.py, model_fallback.py
├── vector_store.py → chromadb
├── memory_pool.py → psutil (optional), gc
├── pipeline_controller.py
└── utils/hashing.py, utils/logger.py, utils/validators.py

rag_engine.py 依赖:
├── vector_store.py
├── config.py
├── llm_utils.py → config.py, litellm (optional)
└── utils/logger.py

api.py 依赖:
├── pipeline.py
├── config.py
└── fastapi (optional)

cli.py 依赖:
├── pipeline.py, config.py, db.py
├── typer, rich
└── import_hub.py
```

### 12.2 可选依赖检测

| 模块 | 检测变量 | 无依赖时的行为 |
|------|----------|----------------|
| `pipeline.py` | `_HAS_RICH` | 回退到简单控制台输出 |
| `memory_pool.py` | `_HAS_PSUTIL` | `_current_rss_mb()` 返回 0.0 |
| `rag_engine.py` | `_LITELLM_AVAILABLE` | LLM 调用返回错误消息 |
| `ai_engine.py` | `_DEPS_AVAILABLE` | extract() 抛出 ImportError |
| `classifier.py` | `_DEPS_AVAILABLE` | 回退到规则分类 |
| `format_converter.py` | `HAS_REPORTLAB`, `HAS_PYTHON_DOCX` | Tier 1 失败，降级到 Tier 2/3 |
| `language_detector.py` | `HAS_PYMUPDF`, `HAS_LANGDETECT` | 返回默认检测结果 |
| `vector_store.py` | `_CHROMA_AVAILABLE` | `count()` 返回 0，`status().available = False` |
| `llm_utils.py` | `_LITELLM_AVAILABLE` | 返回"服务不可用"消息 |

---

## 13. 已知问题与技术债

### 13.1 当前已知问题

1. **MemoryPool 无测试覆盖** — `tests/test_memory_pool.py` 不存在。虽然 MemoryPool 代码简单（218 行），但仍需要单元测试覆盖 gc 触发、leak 检测、record_batch 等逻辑。

2. **`test_format_converter.py` 有 1 个 DeprecationWarning** — pytest 8.0 的 `ignore:with_message` 变更。不阻塞但影响 CI 输出整洁性。绕过方式:
   ```python
   import warnings
   warnings.filterwarnings("default")
   ```

3. **caj2pdf 依赖** — 需要用户手动安装 caj2pdf 或在 config 中指定路径。无法通过 pip 自动安装。

4. **无 psutil 时 MemoryPool 失效** — `_current_rss_mb()` 返回 0.0，gc 永远不触发，leak 检测也不生效。需要用户 `pip install psutil`。

5. **ConversationReport original_path 类型** — `LiteratureRecord.original_path` 是 `Path` 类型，传给 `create_report(original_path=...)` 存为 str，但 `to_dict()` 时如果出现 Path 对象会导致 `json.dump` 失败。已通过 `json.dump(default=str)` 修复，但根源是类型不一致。

6. **`prompt_hybrid_mode` 属性访问方式** — `ai_engine.py` 中 `self._prompt_hybrid_mode` 是 `__init__` 参数，但通过 `getattr(self, "_prompt_hybrid_mode", "append")` 访问。不一致但兼容。

### 13.2 技术债

1. **`conftest.py` 为空** — 很多测试文件重复定义 `_e2e_config` 类似的 fixture，应提取到 conftest.py
2. **测试数据生成函数重复** — `_make_parse_result()`、`_make_knowledge()` 在 `test_e2e_scenarios.py` 和 `test_integration.py` 中重复定义
3. **Pipeline 构造参数膨胀** — `Pipeline.__init__` 有 7 个参数，加上 config 内部 20+ 子配置，理解成本高
4. **Config 类过于庞大** — `SmartLitConfig` 有 20+ 子配置，`config.py` 626 行
5. **`test_task26_batch.py` 中的 gc 测试** — 现在 patch `memory_pool.maybe_gc`，但实际测试语义变了（原来测试 gc.collect 被调用，现在只测试 maybe_gc 被调用）

---

## 14. 剩余任务清单

### Phase 0 补遗

| 任务 | 优先级 | 说明 |
|------|--------|------|
| 写 MemoryPool 单元测试 | **高** | `test_memory_pool.py` 尚不存在，需要覆盖 gc 触发、leak 检测、record_batch 等 |
| B 系列 E2E 测试检查 | 中 | B01-B09 是否也需要补全 7-mock？当前只 mock 了 3 个，处理假 PDF 可能仍有异常开销 |
| VectorStore 压力测试 | 低 | 当前 `test_integration.py` 只有 30 文件的压力测试 |

### Phase 1 (V3 深化收尾)

| 编号 | 任务 | 优先级 |
|------|------|--------|
| P1.2 | 文件预检区分云端/本地后端阈值 | 中 |
| P1.7 | 质量评分 AI 自评 + 引用可追溯 | 中 |
| P1.8 | 学科检测与分类体系统一 (13+1 种对齐) | 中 |
| P1.3 | Obsidian 聚合页增量更新 | 低 |
| P1.4 | 模糊匹配阈值可配置化 | 低 |
| P1.6 | 配置项三级分层管理 | 低 |
| P1.9 | 提示词 Hybrid 策略可配置化 | 低 |
| P1.5 | 飞书对接可用性验证 | 低 |

### Phase 2 (V4 基础设施)

| 编号 | 任务 | 优先级 |
|------|------|--------|
| P2.2 | 文献向量化 pipeline + `smartlit index rebuild` CLI | **高** (VectorStore 已有，需 CLI 集成) |
| P2.3 | WebSocket 进度推送增强 | 中 |
| P2.4 | API 端点审计与补齐 | 中 |
| P2.5 | 统一错误响应格式 `{success, data, error}` | 中 |
| P2.6 | 认证机制完善 (Bearer Token + 过期刷新) | 低 |
| P2.1 | ChromaDB 集成 (已完成) | ✅ |

### Phase 3 (Gradio Web UI + RAG)

| 编号 | 任务 | 优先级 |
|------|------|--------|
| P3.1 | Gradio Web UI 主面板 | **高** |
| P3.2 | RAG 问答界面 | **高** (RAGEngine 已有) |
| P3.3 | 综述生成界面 | 中 (SynthesisEngine 已有) |
| P3.4 | 系统管理界面 | 中 |
| P3.5 | E2E 测试 | 中 |

### Phase 4 (生产部署) + Phase 5 (发布)

| 编号 | 任务 | 优先级 |
|------|------|--------|
| P4.1-P4.3 | 一键部署脚本 / Docker / CI/CD | 低 |
| P5.1-P5.3 | 版本号确认 / CHANGELOG / GitHub Release | 低 |

---

## 15. 新对话启动指南

### 15.1 用户应发给新对话的消息

```
继续 SmartLit V4.0 开发。之前已完成 Phase 0 GA 就绪的 12 个 P0 任务：
Self-RAG 4层、CAJ 解析、MemoryPool、VectorStore 生产增强、
Pipeline 集成、测试修复（1280 全通过）。

请先完整阅读交接文档，理解项目架构后再开始开发：
C:\Users\庸\Documents\文献解析综述库\docs\superpowers\plans\v4\2026-06-11-smartlit-phase0-ga-handoff.md

完成后继续下一个任务。
```

### 15.2 新对话中第一个动作

```bash
cd "C:/Users/庸/Documents/文献解析综述库"
py -3.11 -m pytest tests/ -x -v  # 先确认测试全过
```

### 15.3 快速参考卡片

```yaml
工作目录: C:\Users\庸\Documents\文献解析综述库
分支: codex/phase2-compatibility
Python: py -3.11
测试: py -3.11 -m pytest tests/ -x -v
全量测试: py -3.11 -m pytest tests/ -v  # 1280 tests, ~162s
提交: 直接提交，不需过问
备份: 改动前 git stash 或 git branch backup/xxx
CLI: smartlit --help
入口: smartlit/cli.py → smartlit/pipeline.py → _process_single()
```

### 15.4 参考文档阅读顺序

1. **本文档** — 完整上下文继承
2. `docs/superpowers/plans/v4/2026-06-09-smartlit-4.0-master-plan.md` — V4 总方案
3. `docs/superpowers/plans/v4/2026-06-09-smartlit-4.0-phase1-implementation.md` — Phase 1
4. 后续各 phase 实施计划

### 15.5 关键提醒

- **所有改动前先 git 备份**，出错及时回退
- **Windows 环境**：emoji 不能用、GBK 编码、PowerShell 用 `;` 不用 `&&`
- **测试假 PDF** 一定要 mock 7 个组件，否则单测变压力测试
- **psutil 不是硬依赖**，无 psutil 时 MemoryPool 静默失效（返回 0.0）
- **`LiteratureRecord.original_path` 是 Path 类型**，遇到 JSON 序列化问题时用 `default=str`

---

## 附: 本次会话作者的话

1. **这个项目真正复杂的是它庞大的配置体系和 9 阶段流水线** — 不算测试文件，核心源文件 40 个。任何一个阶段出问题都会让假 PDF 测试变成假 PDF 地狱。B10 从 48s 降到 5.3s 的根本原因是：我们不是在修测试，而是在阻断异常传播链。

2. **MemoryPool 是一个"隐身组件"** — 没有 psutil 时它什么都不做（返回 0.0），但架构意义上它很重要：当用户装上 psutil，gc 自动触发和 leak 检测就自动生效，不需要改一行代码。这是 Python optional dependency 的标准模式。

3. **Phase 0 做完后，项目的基础设施已经足够坚固** — 12 个 P0 任务覆盖了内存管理、CAJ 格式支持、向量存储生产化、RAG 防幻觉、测试加速。下一阶段应该集中精力在用户可见的功能上：Web UI 和 RAG 界面。

4. **不要低估测试维护成本** — 1280 个测试，覆盖了从 Phase 1 到 Phase 5 的所有功能。任何一个新的 pipeline 阶段或者新加的 config 字段，如果处理了假 PDF，就必须加 mock。不加 mock 的代价是 CI 超时崩溃。

5. **关于 `original_path` 的 Path 类型问题** — 这是我见过的最隐蔽的 bug 之一。`LiteratureRecord.original_path` 声明为 `Path` 类型，`create_report(original_path=...)` 参数期望 `str`，但 Python dataclass 不强制类型。`Path` 对象进入 `ConversionReport` 后，在 `to_dict()` → `json.dump()` 时报错。`default=str` 修了症状，没修根源。如果未来有类似问题，改 `LiteratureRecord.original_path` 为 `str` 类型才是彻底修复 — 但要动 migration 代码。
