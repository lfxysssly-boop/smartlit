# SmartLit Phase 1: 核心流水线 MVP 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** 跑通 "PDF文件扫描 → MinerU解析 → AI知识提取 → Obsidian笔记生成" 完整主链路，交付一个可用的CLI工具。

**Architecture:** 分层单体 + 插件化Python项目。Pipeline Engine按顺序串接各模块，每模块有独立接口和降级逻辑。配置驱动(YAML)，状态持久化(SQLite)，AI调用统一走LiteLLM。

**Tech Stack:** Python 3.11+, MinerU, LiteLLM, Instructor, Pydantic, APScheduler, SQLite, ChromaDB, Typer (CLI), PyYAML, Rich

---

## 文件结构总览

    smartlit/
    ├── pyproject.toml
    ├── README.md
    ├── config.default.yaml
    ├── smartlit/
    │   ├── __init__.py
    │   ├── cli.py                    # Typer CLI入口
    │   ├── config.py                 # YAML配置 + Pydantic模型
    │   ├── db.py                     # SQLite状态数据库
    │   ├── models.py                 # 全局数据模型
    │   ├── scanner.py                # 文件夹递归扫描
    │   ├── pdf_processor.py          # PDF解析(MinerU封装)
    │   ├── ai_engine.py              # AI提取(LiteLLM + Instructor)
    │   ├── obsidian_output.py        # Obsidian笔记生成
    │   ├── pipeline.py               # Pipeline编排引擎
    │   └── utils/
    │       ├── __init__.py
    │       ├── hashing.py
    │       ├── logger.py
    │       └── validators.py
    ├── prompts/
    │   ├── system_default.txt
    │   └── extraction_schemas.py
    └── tests/
        ├── conftest.py
        ├── test_config.py ... test_pipeline.py
        └── fixtures/

---

## Task 1: 项目脚手架与配置系统

**Files:** pyproject.toml, config.default.yaml, smartlit/__init__.py, smartlit/config.py, smartlit/models.py, tests/conftest.py, tests/test_config.py

- [ ] Step 1.1: 初始化项目结构
- [ ] Step 1.2: 创建 pyproject.toml (依赖: typer, pydantic, pyyaml, rich, litellm, instructor, minerU, apscheduler, chromadb, pymupdf)
- [ ] Step 1.3: 写失败测试 — test_config.py
- [ ] Step 1.4: 实现 Pydantic 配置模型 (SmartLitConfig, AIConfig, ObsidianConfig 等) + models.py (LiteratureRecord, ProcessingStatus)
- [ ] Step 1.5: 创建 config.default.yaml
- [ ] Step 1.6: 运行测试确认通过
- [ ] Step 1.7: 提交

---

## Task 2: SQLite状态数据库

**Files:** smartlit/db.py, tests/test_db.py

- [ ] Step 2.1: 写失败测试 (upsert, get, update_status, get_pending, exists_by_hash)
- [ ] Step 2.2: 实现 Database 类
- [ ] Step 2.3: 运行测试确认通过
- [ ] Step 2.4: 提交

---

## Task 3: 工具函数

**Files:** smartlit/utils/{__init__.py, hashing.py, logger.py, validators.py}

- [ ] Step 3.1: file_sha256 + generate_file_id
- [ ] Step 3.2: 结构化日志 (Rich + 文件)
- [ ] Step 3.3: 校验器 (citation_format, json_structure, p_value_consistency)
- [ ] Step 3.4: 提交

---

## Task 4: 文件扫描模块

**Files:** smartlit/scanner.py, tests/test_scanner.py

- [ ] Step 4.1: 写失败测试 (PDF发现、隐藏文件、格式过滤、空目录)
- [ ] Step 4.2: 实现 DocumentScanner
- [ ] Step 4.3: 运行测试 + 提交

---

## Task 5: PDF解析模块(MinerU封装)

**Files:** smartlit/pdf_processor.py, tests/test_pdf_processor.py, tests/fixtures/

- [ ] Step 5.1: 创建测试fixtures (模拟MinerU输出)
- [ ] Step 5.2: 写失败测试
- [ ] Step 5.3: 实现 PDFProcessor (ParseResult, process, _run_mineru, _parse_output)
- [ ] Step 5.4: 运行测试(mock) + 提交

---

## Task 6: AI知识提取引擎

**Files:** smartlit/ai_engine.py, prompts/extraction_schemas.py, prompts/system_default.txt, tests/test_ai_engine.py

- [ ] Step 6.1: 定义输出Schema (ExtractedKnowledge, KeyFinding, CitationInfo)
- [ ] Step 6.2: 创建系统提示词 (防幻觉原则)
- [ ] Step 6.3: 写失败测试
- [ ] Step 6.4: 实现 AIEngine (LiteLLM + Instructor + 引用校验)
- [ ] Step 6.5: 运行测试 + 提交

---

## Task 7: Obsidian笔记生成模块

**Files:** smartlit/obsidian_output.py, tests/test_obsidian_output.py

- [ ] Step 7.1: 写失败测试 (frontmatter, wiki链接, 文件名清理)
- [ ] Step 7.2: 实现 ObsidianWriter
- [ ] Step 7.3: 运行测试 + 提交

---

## Task 8: Pipeline编排引擎

**Files:** smartlit/pipeline.py, tests/test_pipeline.py

- [ ] Step 8.1: 写失败测试 (端到端 + 失败隔离)
- [ ] Step 8.2: 实现 Pipeline (run, _process_single)
- [ ] Step 8.3: 运行测试 + 提交

---

## Task 9: CLI命令行界面

**Files:** smartlit/cli.py

- [ ] Step 9.1: 实现CLI (Typer: run, status, init)
- [ ] Step 9.2: 验证CLI
- [ ] Step 9.3: 提交

---

## Task 10: 端到端集成验证

- [ ] Step 10.1: 全量测试
- [ ] Step 10.2: 代码质量检查 (ruff)
- [ ] Step 10.3: 干运行测试
- [ ] Step 10.4: 最终提交 — Phase 1 MVP完成

---

## 后续阶段概要

### Phase 2: 格式兼容与体验提升
- Zotero自动对接
- 格式转换(CAJ/NH/KDH → PDF, 3层降级)
- PDF清洗(密码、旋转、水印)
- AI调用缓存 + Token预算
- 文件监控(watchdog)

### Phase 3: 高级功能
- RAG证据检索(ChromaDB)
- Discussion辅助 + 综述生成(防幻觉校验)
- 多知识库同步
- WebUI(Gradio/Streamlit)

### Phase 4: 稳定性与生态
- 兼容性测试矩阵
- 提示词模板社区共建
- 插件化架构 + 插件市场