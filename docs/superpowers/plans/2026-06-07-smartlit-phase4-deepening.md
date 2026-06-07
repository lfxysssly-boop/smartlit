# SmartLit Phase 4: 深化优化与生产部署 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan.
> **重要**: 本计划是 Phase 3 会话在上下文接近极限时编写的完整交接文档。请严格按照本文档执行，不要重复已完成的工作。

---

## 完整上下文继承

### 项目概述
SmartLit 学术文献智能处理系统。核心链路：PDF → 解析 → AI提取 → Obsidian笔记。

**仓库位置：** `C:\Users\庸\Documents\文献解析综述库`
**当前分支：** `codex/phase2-compatibility`（包含 Phase 1/2/3 全部提交）
**Python：** py -3.11
**测试命令：** `py -3.11 -m pytest tests/ -v`
**当前测试：** **208 tests, all passing**
**PowerShell 注意：** 用 `;` 不用 `&&`，中文路径用引号包裹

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
- 真实LLM接入 (LiteLLM + Instructor, optional deps) — `smartlit/ai_engine.py`
- PDF清洗 (密码/旋转/水印/元数据) — `smartlit/pdf_cleaner.py`
- 格式转换 (CAJ/NH/KDH/DOCX→PDF, 3层降级) — `smartlit/format_converter.py`
- Zotero对接 (自动发现SQLite, 读取元数据, 导出BibTeX) — `smartlit/zotero_connector.py`
- 文件监控 (watchdog, 2秒防抖) — `smartlit/watcher.py`
- 统一转换器 (MinerU 5种后端 + markitdown) — `smartlit/markdown_converter.py`

### Phase 3 已完成（生产化与集成）
- **Task 17 并发处理**: `concurrent.futures.ThreadPoolExecutor` + `threading.Lock` 线程安全统计
  - `pipeline.py`: `_process_concurrent()` 方法，max_concurrent=5（来自 AIConfig）
  - SQLite 跨线程访问: `check_same_thread=False` in `db.py`
- **Task 18 错误恢复**: `resume` / `retry_failed` 模式
  - `pipeline.py`: `run(resume=False, retry_failed=False)`
  - `db.py`: `get_failed_records()`, `get_records_by_status()`, `get_all_records()`, `get_status_counts()`
  - CLI: `--resume / -r` 和 `--retry-failed` 标志
- **Task 19 提示词模板系统**: 15个YAML模板（13个学科 + default + medical旧版）
  - `smartlit/prompt_manager.py`: PromptManager 类，Jinja2/str.format 渲染
  - `prompts/templates/*.yaml`: 哲学、经济学、法学、教育学、文学、历史学、理学、工学、农学、医学、军事学、管理学、艺术学
  - 每个模板包含：system_prompt（从学科专家角度编写）+ user_prompt_template
  - CLI: `smartlit prompts list` / `smartlit prompts --template <name>`
- **Task 20 Web API (FastAPI)**: `smartlit/api.py`
  - 端点: `/health`, `/process`, `/status/{id}`, `/records`（分页）, `/watch/start`, `/watch/stop`
  - `config.py`: `APIConfig` (enabled, host, port, auth_token)
  - `create_app(config, pipeline)` 工厂函数
- **Task 21 批量导出**: `smartlit/exporter.py`
  - BibTeX, RIS, CSV, JSON 导出 + Markdown 报告
  - CLI: `smartlit export --format bibtex --output refs.bib`
  - CLI: `smartlit report --output report.md`
- **Task 22 Obsidian增强**: `smartlit/obsidian_output.py`
  - Dataview 兼容 frontmatter: `type: literature`, `status: completed`, `source_file`
  - Jinja2 自定义笔记模板 (template_dir 配置)
  - Zotero 双向链接 (zotero_key 参数)
  - 笔记更新模式 (update_existing=True 时追加而非覆盖)
  - `config.py`: ObsidianConfig 新增 `template_dir`, `update_existing`
- **Task 23 CLI增强**: `smartlit/cli.py`
  - `smartlit check` — 环境检查（Python版本、依赖、数据库）
  - `smartlit stats` — 详细统计（各状态数量、缓存命中率）
  - `smartlit clean` — 清理临时文件
  - `smartlit config show` — 显示生效配置（敏感值掩码）

---

## 当前文件结构（Phase 3 完成后）
```
C:\Users\庸\Documents\文献解析综述库\
├── config.default.yaml          # 默认配置
├── pyproject.toml
├── smartlit/
│   ├── __init__.py              # version = "0.1.0"
│   ├── ai_engine.py             # AI提取 (LiteLLM+Instructor, cache集成)
│   ├── api.py                   # [Phase3] FastAPI REST API
│   ├── cache.py                 # AI缓存 (SQLite)
│   ├── cli.py                   # CLI (run/status/init/watch/check/stats/clean/config/export/report/prompts)
│   ├── config.py                # 配置系统 (Pydantic v2) + APIConfig
│   ├── db.py                    # 状态数据库 (SQLite, check_same_thread=False)
│   ├── exporter.py              # [Phase3] 批量导出 (BibTeX/RIS/CSV/JSON/Report)
│   ├── format_converter.py      # 格式转换 (3层降级)
│   ├── markdown_converter.py    # 统一转换器 (5种后端+markitdown)
│   ├── models.py                # 数据模型 (ProcessingStatus, LiteratureRecord)
│   ├── obsidian_output.py       # Obsidian笔记输出 (Dataview/Jinja2/Zotero/Update)
│   ├── pdf_cleaner.py           # PDF清洗
│   ├── pdf_processor.py         # PDF处理 (代理到MarkdownConverter)
│   ├── pipeline.py              # 流水线编排 (并发+恢复)
│   ├── prompt_manager.py        # [Phase3] 提示词模板管理器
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
│   ├── system_default.txt       # AI系统提示词（中文）
│   └── templates/               # [Phase3] 13个学科YAML模板 + default + medical
│       ├── default.yaml
│       ├── medical.yaml         # 旧版英文医学模板（保留兼容）
│       ├── philosophy.yaml      # 哲学
│       ├── economics.yaml       # 经济学
│       ├── law.yaml             # 法学
│       ├── education.yaml       # 教育学
│       ├── literature.yaml      # 文学
│       ├── history.yaml         # 历史学
│       ├── science.yaml         # 理学
│       ├── engineering.yaml     # 工学
│       ├── agriculture.yaml     # 农学
│       ├── medicine.yaml        # 医学（新版中文）
│       ├── military.yaml        # 军事学
│       ├── management.yaml      # 管理学
│       └── arts.yaml            # 艺术学
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── fixtures/
    │   └── sample_mineru_output.json
    ├── test_ai_engine.py        # 9 tests
    ├── test_api.py              # [Phase3] 10 tests
    ├── test_cache.py            # 14 tests
    ├── test_config.py           # 3 tests
    ├── test_db.py               # 4 tests
    ├── test_exporter.py         # [Phase3] 10 tests
    ├── test_format_converter.py # 34 tests
    ├── test_markdown_converter.py # 22 tests
    ├── test_obsidian_enhanced.py  # [Phase3] 9 tests
    ├── test_obsidian_output.py  # 4 tests
    ├── test_pdf_cleaner.py      # 13 tests
    ├── test_pdf_processor.py    # 7 tests
    ├── test_pipeline.py         # 2 tests
    ├── test_prompt_manager.py   # [Phase3] 9 tests
    ├── test_scanner.py          # 4 tests
    ├── test_task17_concurrent.py # [Phase3] 6 tests
    ├── test_task18_recovery.py  # [Phase3] 11 tests
    ├── test_watcher.py          # 18 tests
    └── test_zotero_connector.py # 23 tests
```

### 关键技术决策（已确定，不要更改）
1. **MinerU 用 Cloud API**（本地依赖链太复杂）
   - Agent API（免token）：10MB/20页，超限自动分块
   - v4 API（需token）：200MB/200页
2. **Python 3.11**（py -3.11）
3. **所有外部API调用必须mock**
4. **Windows环境**：CLI避免emoji，注意GBK编码，PowerShell用`;`不用`&&`
5. **Optional imports**：litellm, instructor, pypdf, watchdog, markitdown, magic_pdf, fastapi, jinja2 都是可选依赖
6. **Pipeline.db 默认使用 config.database.path**（Phase 3 修复）
7. **SQLite check_same_thread=False**（支持并发访问）

### Phase 3 会话中遇到的重要问题与解决方案
1. **JS写中文Unicode问题**: Node.js模板字面量中的 `\uXXXX` 会被写成字面转义序列而非实际中文字符。解决方案：用 Python 脚本写含中文的文件。
2. **SQLite线程安全**: `ThreadPoolExecutor` 中跨线程访问 SQLite 需要 `check_same_thread=False`。
3. **Pipeline.db路径**: Pipeline 构造函数的 `db_path` 参数默认值 `"smartlit.db"` 会忽略 `config.database.path`。已修复为优先使用 config。
4. **API测试隔离**: FastAPI TestClient 的 Pipeline 需要通过 `create_app(config, pipeline)` 注入，否则每个请求会创建新 Pipeline 实例。
5. **PromptManager渲染**: 当 Jinja2 可用时，`{var}` 语法不会被 Jinja2 渲染（Jinja2 用 `{{ var }}`）。已修复为智能检测。

---

## Phase 4 任务列表

### Task 24: 提示词系统深度集成
- 修改 `smartlit/ai_engine.py`，使用 PromptManager 替代硬编码的 system_prompt
- 支持按学科自动选择模板（基于文件名/目录/元数据推断）
- 支持用户在配置中指定默认模板: `AIConfig.default_template: str = "default"`
- PromptManager 的 `render()` 需要接收完整的文献元数据 (title, authors, year, content)
- 测试：模板选择逻辑、渲染集成、回退机制

### Task 25: 质量反馈与评估系统
- 新建 `smartlit/quality.py` + tests
- 对 AI 提取结果进行自动质量评估：
  - 摘要长度检查（过短可能信息不足）
  - 关键发现数量检查（0个可能提取失败）
  - 引用格式验证（与原文引用列表交叉验证）
  - 结构完整性（必填字段是否为空）
- 质量评分: 0-100 分，记录到 LiteratureRecord
- 低质量结果自动标记为需人工审核
- 测试：各种质量场景的评分

### Task 26: 批量处理优化
- 修改 `smartlit/pipeline.py`
- 支持 `batch_size` 参数：控制一次处理的文献数量
- 支持内存友好的流式处理：处理完一批后释放资源
- 支持处理进度持久化（中断后从上次批次继续，而非从头）
- 进度条: 使用 `rich.progress` 显示总体进度
- 测试：批次边界、中断恢复、内存使用

### Task 27: 增强错误处理与日志
- 修改所有模块的异常处理
- 统一错误码体系（定义 SmartLitError 基类及子类）
- 结构化日志（JSON格式，便于后续分析）
- 错误报告：失败时生成详细的错误报告（包含上下文、堆栈、输入摘要）
- 日志级别可按模块配置
- 测试：错误码、日志格式、错误报告内容

### Task 28: 配置系统增强
- 修改 `smartlit/config.py`
- 支持环境变量覆盖（`SMARTLIT_AI_MODEL`, `SMARTLIT_DB_PATH` 等）
- 支持多环境配置（dev/staging/prod profiles）
- 配置验证增强：检查路径是否存在、端口范围、依赖是否可用
- 支持 `smartlit config validate` 命令
- 测试：环境变量覆盖、profile切换、验证规则

### Task 29: Web API 增强
- 修改 `smartlit/api.py`
- WebSocket 支持：实时推送处理进度
- 批量处理端点: `POST /process/batch` — 批量提交文件
- 导出端点: `GET /export/{format}` — 在线导出
- API 文档自动生成（FastAPI 自带 Swagger/ReDoc）
- 速率限制: 防止 API 被滥用
- 测试：WebSocket、批量处理、导出端点

### Task 30: 集成测试与端到端验证
- 新建 `tests/test_integration.py`
- 端到端测试：从配置加载到最终输出完整链路
- 使用真实的示例 PDF（小型）测试完整流程
- 性能基准：记录各阶段耗时
- 压力测试：并发处理多个文件
- 测试：完整链路、性能指标、并发压力

---

## 建议执行顺序
1. **Task 24** (提示词深度集成) → AI质量基础
2. **Task 25** (质量反馈) → 质量保障
3. **Task 26** (批量优化) → 性能与可靠性
4. **Task 27** (错误处理) → 系统健壮性
5. **Task 28** (配置增强) → 运维体验
6. **Task 29** (API增强) → 接口扩展
7. **Task 30** (集成测试) → 最终验证

## 风险登记册（继承+新增）
- R1 CAJ兼容性差(致命) — 已部分缓解（3层降级）
- R2 水印误伤(中等) — 已缓解（3级模式）
- R3 API成本爆炸(致命) — 已缓解（缓存+granularity）
- R4 软件库版本升级(中等) — optional imports缓解
- R5 AI虚假引用(致命) — citation validation已实现
- R6 MinerU大文件OOM(已解决) — 自动分块
- R7 FastAPI依赖增加复杂度(中等) — 已实现
- R8 Jinja2模板注入(低) — 模板来源受控
- **R9 提示词模板质量参差(中等)** — Task 24 风险，需逐学科验证
- **R10 并发数据库锁竞争(中等)** — Phase 3 已用 check_same_thread=False 缓解
- **R11 内存压力(中等)** — Task 26 风险，大批量处理时

## 环境（继承不变）
- Python: py -3.11
- MinerU: Cloud API (backend="cloud_agent")
- Git: C:\Users\庸\Documents\文献解析综述库
- Branch: codex/phase2-compatibility
- Windows: CLI避免emoji，注意GBK编码
- PowerShell: 用`;`不用`&&`
- 所有外部API调用必须mock
- Optional imports: litellm, instructor, pypdf, watchdog, markitdown, magic_pdf, fastapi, jinja2, rich, typer
