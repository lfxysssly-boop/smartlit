# SmartLit Phase 3: 生产化与集成 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan.

---

## 完整上下文继承

### 项目概述
SmartLit 学术文献智能处理系统。核心链路：PDF → 解析 → AI提取 → Obsidian笔记。

**仓库位置：** `C:\Users\庸\Documents\文献解析综述库`
**分支：** `codex/phase2-compatibility`（含 Phase 2 全部提交）
**Python：** py -3.11
**测试命令：** `py -3.11 -m pytest tests/ -v`

### Phase 1 已完成（基础架构）
- 配置系统 (Pydantic v2 + YAML) — `smartlit/config.py`
- SQLite状态数据库 (SHA256去重) — `smartlit/db.py`
- 文件扫描 (递归+过滤) — `smartlit/scanner.py`
- PDF解析 (MinerU Cloud API) — `smartlit/pdf_processor.py`
- AI引擎 (桩代码) — `smartlit/ai_engine.py`
- Obsidian输出 (Markdown+frontmatter+wiki链接) — `smartlit/obsidian_output.py`
- Pipeline编排 (5阶段串接) — `smartlit/pipeline.py`
- CLI (run/status/init) — `smartlit/cli.py`
- 数据模型 — `smartlit/models.py`
- 工具函数 — `smartlit/utils/` (hashing.py, logger.py, validators.py)
- Prompt模板 — `prompts/` (extraction_schemas.py, system_default.txt)

### Phase 2 已完成（格式兼容与体验提升）
- AI调用缓存 (SQLite, 永久TTL) — `smartlit/cache.py`
- 真实LLM接入 (LiteLLM + Instructor, optional deps) — 修改 `smartlit/ai_engine.py`
- PDF清洗 (密码/旋转/水印/元数据) — `smartlit/pdf_cleaner.py`
- 格式转换 (CAJ/NH/KDH/DOCX→PDF, 3层降级) — `smartlit/format_converter.py`
- Zotero对接 (自动发现SQLite, 读取元数据, 导出BibTeX) — `smartlit/zotero_connector.py`
- 文件监控 (watchdog, 2秒防抖) — `smartlit/watcher.py`
- 统一转换器 (MinerU 5种后端 + markitdown) — `smartlit/markdown_converter.py`
- CLI扩展 (watch命令) — 修改 `smartlit/cli.py`
- 配置扩展 (CleanerConfig, ConverterConfig, ZoteroConfig, MinerUConfig增强) — 修改 `smartlit/config.py`

### 当前文件结构
```
C:\Users\庸\Documents\文献解析综述库\
├── config.default.yaml          # 默认配置
├── pyproject.toml
├── smartlit/
│   ├── __init__.py
│   ├── ai_engine.py             # AI提取 (LiteLLM+Instructor, cache集成)
│   ├── cache.py                 # AI缓存 (SQLite)
│   ├── cli.py                   # CLI (run/status/init/watch)
│   ├── config.py                # 配置系统 (Pydantic v2)
│   ├── db.py                    # 状态数据库 (SQLite)
│   ├── format_converter.py      # 格式转换 (3层降级)
│   ├── markdown_converter.py    # 统一转换器 (5种后端+markitdown)
│   ├── models.py                # 数据模型
│   ├── obsidian_output.py       # Obsidian笔记输出
│   ├── pdf_cleaner.py           # PDF清洗
│   ├── pdf_processor.py         # PDF处理 (代理到MarkdownConverter)
│   ├── pipeline.py              # 流水线编排
│   ├── scanner.py               # 文件扫描
│   ├── watcher.py               # 文件监控
│   ├── zotero_connector.py      # Zotero对接
│   └── utils/
│       ├── __init__.py
│       ├── hashing.py           # SHA256, file_id生成
│       ├── logger.py            # 日志配置
│       └── validators.py        # 引用格式验证
├── prompts/
│   ├── __init__.py
│   ├── extraction_schemas.py    # Pydantic schema (ExtractedKnowledge)
│   └── system_default.txt       # AI系统提示词
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── fixtures/
    │   └── sample_mineru_output.json
    ├── test_ai_engine.py        # 9 tests
    ├── test_cache.py            # 14 tests
    ├── test_config.py           # 3 tests
    ├── test_db.py               # 4 tests
    ├── test_format_converter.py # 34 tests
    ├── test_markdown_converter.py # 22 tests
    ├── test_obsidian_output.py  # 4 tests
    ├── test_pdf_cleaner.py      # 13 tests
    ├── test_pdf_processor.py    # 7 tests
    ├── test_pipeline.py         # 2 tests
    ├── test_scanner.py          # 4 tests
    ├── test_watcher.py          # 18 tests
    └── test_zotero_connector.py # 23 tests
```

### 关键技术决策（已确定，不要更改）
1. **MinerU 用 Cloud API**（本地依赖链太复杂）
   - Agent API（免token）：10MB/20页，超限自动分块
   - v4 API（需token）：200MB/200页
   - 许可证：v3.1.0+ Apache 2.0 自定义，商业友好
2. **Python 3.11**（py -3.11）
3. **所有外部API调用必须mock**
4. **Windows环境**：CLI避免emoji，注意GBK编码，PowerShell用`;`不用`&&`
5. **Optional imports**：litellm, instructor, pypdf, watchdog, markitdown, magic_pdf 都是可选依赖，用 try/except 导入

### 当前测试状态
- **153 tests, all passing**
- 运行命令：`cd C:\Users\庸\Documents\文献解析综述库 && py -3.11 -m pytest tests/ -v`

---

## Phase 3 任务列表

### Task 17: 并发处理
- 修改 `smartlit/pipeline.py`
- 利用已有的 `AIConfig.max_concurrent = 5`
- 使用 `asyncio` 或 `concurrent.futures.ThreadPoolExecutor` 并行处理多个文献
- 扫描和去重阶段保持串行，PDF解析+AI提取+Obsidian保存阶段并发
- 加入进度条（rich.progress）
- 测试：验证并发数限制、异常隔离

### Task 18: 错误恢复与断点续传
- 修改 `smartlit/pipeline.py` + `smartlit/db.py`
- 利用已有的 `ProcessingStatus` 枚举（PENDING/SCANNING/PARSING/EXTRACTING/SAVING/COMPLETED/FAILED/SKIPPED）
- `run()` 方法支持 `resume` 模式：只处理 status != COMPLETED 的记录
- 失败记录可重试（`--retry-failed` CLI选项）
- 每个阶段的错误信息记录到 `error_message` 字段
- 测试：模拟中途失败后恢复

### Task 19: Prompt模板系统
- 新建 `smartlit/prompt_manager.py` + tests
- 从 `prompts/` 目录加载多个模板（YAML格式）
- 支持按学科领域选择模板（如医学、工程、社科）
- 模板变量替换（{title}, {authors}, {year}等）
- CLI命令：`smartlit prompts list` / `smartlit prompts --template medical`
- 修改 `ai_engine.py` 使用 PromptManager
- 已有配置项：`AIConfig.default_granularity`
- 测试：模板加载、变量替换、不存在模板回退

### Task 20: Web API（FastAPI）
- 新建 `smartlit/api.py` + tests
- FastAPI REST API，端点：
  - `POST /process` — 提交文件处理
  - `GET /status/{file_id}` — 查询处理状态
  - `GET /records` — 列出所有记录（分页）
  - `POST /watch/start` — 启动文件监控
  - `POST /watch/stop` — 停止文件监控
  - `GET /health` — 健康检查
- 复用现有 Pipeline/Database，不重新实现逻辑
- 配置项：`APIConfig`（host, port, auth_token）
- 测试：使用 FastAPI TestClient，mock Pipeline

### Task 21: 批量导出与报告
- 新建 `smartlit/exporter.py` + tests
- 支持导出格式：BibTeX, RIS, CSV, JSON
- 从 Database 读取已完成的记录
- 生成处理报告（Markdown格式）：成功/失败/跳过统计
- CLI命令：`smartlit export --format bibtex --output refs.bib`
- CLI命令：`smartlit report --output report.md`
- 测试：各格式导出、空数据库处理

### Task 22: 增强Obsidian集成
- 修改 `smartlit/obsidian_output.py` + tests
- 支持 Obsidian Dataview 插件兼容的 frontmatter 字段
- 支持自定义笔记模板（Jinja2）
- 支持双向链接到Zotero条目（利用zotero_connector的key）
- 支持笔记更新（已有笔记不覆盖，而是追加或提示）
- 配置项：`ObsidianConfig.template_dir`, `ObsidianConfig.update_existing`
- 测试：模板渲染、Dataview字段、链接格式

### Task 23: 健全性检查与CLI增强
- 修改 `smartlit/cli.py`
- 新增命令：
  - `smartlit check` — 环境检查（Python版本、依赖、API连接、Zotero发现）
  - `smartlit stats` — 显示详细统计（缓存命中率、处理速度、各状态数量）
  - `smartlit clean` — 清理临时文件和过期缓存
  - `smartlit config show` — 显示当前生效配置
- 测试：各命令输出、环境模拟

---

## 建议执行顺序
1. Task 18 (错误恢复) → 基础可靠性
2. Task 17 (并发处理) → 性能提升
3. Task 19 (Prompt模板) → AI质量提升
4. Task 21 (批量导出) → 数据输出
5. Task 22 (Obsidian增强) → 笔记质量
6. Task 20 (Web API) → 接口扩展
7. Task 23 (CLI增强) → 运维体验

## 风险登记册
R1 CAJ兼容性差(致命) — 已部分缓解（3层降级）
R2 水印误伤(中等) — 已缓解（3级模式，默认最安全）
R3 API成本爆炸(致命) — 已缓解（缓存系统+granularity控制）
R4 软件库版本升级(中等) — optional imports缓解
R5 AI虚假引用(致命) — citation validation已实现
R6 MinerU大文件OOM(已解决) — 自动分块
R7 FastAPI依赖增加复杂度(中等) — Task 20风险
R8 Jinjia2模板注入(低) — 模板来源受控

## 环境
- Python: py -3.11
- MinerU: Cloud API (backend="cloud_agent")
- Git: C:\Users\庸\Documents\文献解析综述库
- Branch: codex/phase2-compatibility
- Windows: CLI避免emoji，注意GBK编码
- PowerShell: 用`;`不用`&&`
- 所有外部API调用必须mock
- Optional imports: litellm, instructor, pypdf, watchdog, markitdown, magic_pdf, fastapi, jinja2
