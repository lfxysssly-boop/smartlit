# SmartLit

学术文献智能处理系统

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10--3.13-blue)](https://www.python.org)
[![Version](https://img.shields.io/badge/version-0.0.1-blue)]()
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)]()

SmartLit 自动化完成学术文献的完整生命周期管理：文件扫描、去重、格式转换、质量验证、PDF 清洗、语言/OCR 检测、解析、AI 提取、质量评估、学科分类、Obsidian 笔记导出，以及多目标同步。

---

## 功能特性

- **9 阶段自动化流水线**：扫描+去重 > 转换 > 验证 > 清洗 > 检测 > 解析 > 提取 > 评估 > 分类 > 保存+同步
- **4 层 Self-RAG 反幻觉引擎**：检索决策、相关性过滤、事实验证、有用性检查 — 附带来源页码引用
- **知识综述生成**：4 类学术综述（研究现状、方法对比、文献综述、空白分析），附带引用验证
- **多格式支持**：PDF、DOCX、LaTeX、Markdown、HTML，以及中文学术格式（CAJ、NH、KDH、WD、VIP）
- **Obsidian 集成**：自动生成结构化笔记，支持 Dataview 元数据、Wiki 链接和知识图谱
- **向量检索**：使用 ChromaDB 建索引和查询
- **CAJ 文件识别**：识别部分格式，转换依赖外部工具
- **内存管理**：批处理时跟踪内存使用情况
- **实时进度**：WebSocket 流水线监控，支持暂停/继续/停止控制
- **Web 界面**：React 19 + TypeScript + TailwindCSS 仪表板，8 个标签页
- **多目标同步**：Notion、飞书多维表格、Webhook 通知（HMAC-SHA256 签名）
- **模型降级链**：多 LLM 模型自动降级，每模型可配置重试次数

## 诚实声明

SmartLit 追求实用而非完美。请注意以下事项：

- **CAJ 格式**：识别文件头不等于成功提取正文。转换需另装 `caj2pdf` 等工具；占位 PDF 只表示需要手动转换。
- **RAG 回答**：AI 回答会附带来源页码，但重要内容请核对原文
- **大文件处理**：处理超过 100 页的 PDF 或 50 篇以上的批量任务可能消耗较多内存（>500MB），建议分批处理
- **OCR**：默认的 MarkItDown 适用于文本型 PDF。检测到扫描件不代表能执行 OCR，需另配支持 OCR 的解析器。
- **水印处理**：基础水印抑制可处理标准学术水印图案，复杂水印可能无法完全去除

## 快速开始

### 环境要求

- 推荐 Python 3.11 或 3.12。包元数据中更宽的版本范围并不代表全部经过测试。
- Node.js 22.12+
- Git

### 安装

```bash
# 克隆仓库
git clone https://github.com/lfxysssly-boop/smartlit.git
cd smartlit

# 安装 Python 依赖
pip install -e .

# 安装前端依赖并构建
cd web
npm ci
npm run build
cd ..
```

### 运行

```bash
# 从仓库根目录启动本机 API（使用代码默认值，不读取 YAML）
python -m uvicorn smartlit.api:create_app --factory --host 127.0.0.1 --port 2659

# 打开 Web 界面
# http://127.0.0.1:2659/
```

仅在本机使用。浏览器界面不会自动附加 API 令牌。见[本地运行指南](docs/deployment.md)。

### 本地测试

```bash
pip install -e ".[dev]"
python -m pytest tests/test_api_route_contract.py tests/test_local_parsing.py tests/test_package_resources.py --timeout=30 -q
```

## 配置说明

CLI 使用 `config.default.yaml`，也可以用 `python -m smartlit init` 生成 `config.yaml`，再用 `python -m smartlit run --config config.yaml --dry-run` 只预览扫描结果。`run` 是处理命令，不是 Web 服务。

**文档上传权限**：默认用本机 MarkItDown。选择 MinerU 云端后端后，仍需在受信任的 CLI 配置中明确设置 `mineru.allow_cloud_upload: true` 才会上传文件名和文档。旧配置、令牌和自动回退不会单独开启上传。启用前请核实服务商的数据留存政策。该开关仅控制 MinerU，不阻止 AI 提取或分类服务接收解析文本，也不影响其他同步服务。详见[配置参考](docs/configuration-reference.md)。

| 配置项 | 默认值 | 说明 |
|-------|--------|------|
| `api.port` | 2659 | 服务端口 |
| `api.allow_origins` | ["*"] | CORS 允许的域名 |
| `ai.model` | gpt-4o-mini | 默认 LLM 模型 |
| `ai.api_key_env` | OPENAI_API_KEY | API 密钥的环境变量名 |
| `database.path` | smartlit.db | SQLite 数据库路径 |
| `obsidian.vault_path` | — | Obsidian 仓库目录 |

所有 API 密钥均通过环境变量读取，详见 `config.default.yaml`。

## API 参考

交互式 API 文档：`http://127.0.0.1:2659/docs`（OpenAPI 格式）

关键端点：

- `GET /api/health` — 健康检查（含版本号）
- `GET /api/stats` — 文献库统计
- `GET /api/records` — 列出所有文献
- `POST /api/process` — 处理单个文件
- `POST /api/rag/query` — RAG 问答
- `POST /api/synthesis/generate` — 生成综述
- `GET /api/synthesis/types` — 综述类型列表
- `WebSocket /ws/progress` — 实时流水线进度

## 架构说明

```
smartlit/              # Python 后端（FastAPI，30+ 模块）
├── pipeline.py        # 核心 9 阶段流水线编排器
├── api.py             # HTTP API（37+ 端点）
├── rag_engine.py      # 4 层 Self-RAG 反幻觉引擎
├── synthesis_engine.py     # 知识综述生成器
├── ai_engine.py       # AI 提取引擎（LiteLLM + Instructor）
├── vector_store.py    # ChromaDB 集成（生产级优化）
├── config.py          # Pydantic v2 配置系统
├── db.py              # SQLite 状态数据库
├── classifier.py      # LLM/规则/集成分类
├── pdf_cleaner.py     # PDF 清洗流水线
├── format_converter.py     # 多格式转换（CAJ、DOCX 等）
├── markdown_converter.py   # MinerU 云端/本地解析后端
├── obsidian_output.py      # Obsidian 笔记生成器
├── memory_pool.py     # 批量处理内存管理
├── cli.py             # Typer 命令行界面
├── sync/              # Notion、飞书、Webhook 同步
├── parsers/           # CAJ 原生解析器
└── utils/             # 哈希、日志、验证工具

web/                   # React 前端（Vite + TypeScript）
├── src/
│   ├── App.tsx
│   ├── components/    # 8 个标签页
│   └── ...
└── dist/              # 构建产物（由 FastAPI 托管）
```

## 已知限制

- **Python 3.14**：因依赖兼容性问题暂不支持（Pydantic、ChromaDB）
- **CAJ/NH/KDH 格式**：NH/KDH 无可用的开源解析器；CAJ v6.x 和加密文件需手动转换为 PDF
- **水印去除**：可处理标准学术水印图案，复杂水印可能无法完全去除
- **RAG 延迟**：首次查询可能较慢（约 5-10 秒），因 ChromaDB 需加载向量索引
- **SQLite**：极高并发写入（>100 同时连接）可能触发事务限制
- **Windows 路径**：配置中所有路径请使用正斜杠或转义反斜杠

## 格式支持说明

### 原生支持

PDF、DOCX 文件可直接处理，保真度高。

### 需转换的格式

以下中文学术格式需要先转换才能处理：

| 格式 | 来源 | 状态 | 建议 |
|------|------|------|------|
| `.caj` | 中国知网 (CNKI) | **caj2pdf CLI**（Tier 1）、LibreOffice（Tier 2）、降级 stub（Tier 3） | 安装 `caj2pdf`（GitHub）效果最佳 |
| `.nh` | CNKI 罕见格式 | 无开源解析器 | **从 CNKI 导出为 PDF** |
| `.kdh` | CNKI 罕见格式 | 无开源解析器 | **从 CNKI 导出为 PDF** |
| `.wd` | 万方数据 | 专有二进制格式 | **从万方网站导出为 RIS/BibTeX** |
| `.vip` | 维普 (CQVIP) | 专有二进制格式 | **从 CQVIP 网站导出为 RIS/BibTeX** |

SmartLit 提供主流文献管理工具的导入指南：

```bash
smartlit import guide zotero     # Zotero 导入指南
smartlit import guide mendeley   # Mendeley 导入指南
smartlit import guide endnote    # EndNote 导入指南
smartlit import guide noteexpress # NoteExpress 导入指南
```

CAJ 文件的推荐备用工作流：

1. 在 CAJViewer 中打开文件
2. 文件 > 打印 > Microsoft Print to PDF
3. 将生成的 PDF 放入扫描目录

## 许可证

MIT — 详见 [LICENSE](LICENSE) 文件。

### 第三方许可证

**PyMuPDF (fitz)**：本软件使用 PyMuPDF（AGPL-3.0 许可证）进行 PDF 操作，包括页数检测、文本提取、边框裁剪和空白页移除。如果您修改并分发使用了 PyMuPDF 的代码，您的作品必须采用 AGPL-3.0 许可。如需在商业用途中避免 AGPL 义务，请从 Artifex Software 获得单独许可。

其他依赖项按其各自的开源许可证（MIT、Apache 2.0、BSD）使用。
