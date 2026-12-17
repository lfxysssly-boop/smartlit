# 配置参考

SmartLit 使用 YAML 配置文件，默认路径 `config.default.yaml`。

## 配置结构

### scan — 扫描配置

```yaml
scan:
  scan_dir: "~/Documents/文献库"          # 扫描目录
  file_extensions: [".pdf", ".caj", ".nh", ".kdh", ".docx", ".wd", ".vip"]
  ignore_patterns: ["*.tmp", ".*", "~*"]  # 忽略模式
  watch_mode: false                        # 文件监控模式
```

### database — 数据库配置

```yaml
database:
  path: "smartlit.db"  # SQLite 数据库路径
```

### ai — AI 提取配置

```yaml
ai:
  model: "gpt-4o-mini"             # LLM 模型
  api_base: null                    # API 基础 URL（null 使用默认）
  api_key_env: "OPENAI_API_KEY"    # API Key 环境变量名
  default_granularity: "minimal"   # 提取粒度: minimal / standard / full_text
  max_retries: 3                   # 最大重试次数
  timeout_seconds: 120             # 超时时间
  max_concurrent: 1                # 文档处理仅支持单工作线程
  temperature: 0.1                 # 温度参数
  cache_enabled: true              # 启用缓存
  input_format: "auto"             # 输入格式: auto / md / json
  prompt_source: "file"            # 提示词来源: file / ai_generated / custom / hybrid
  custom_prompt_path: null          # 自定义提示词路径
```

### mineru — 文档解析配置

默认使用本机 MarkItDown。仅在启用 MinerU、显式设置 `allow_cloud_upload: true`、并选用 `cloud_agent` 或 `cloud_v4` 时才允许上传文件名和文档。Office 专用后端也遵守同样的限制。令牌或 `SMARTLIT_MINERU_BACKEND` 本身不代表授权。原有云端配置缺少许可时，若开启回退则尝试本机解析，否则解析失败。自动回退仅尝试本机后端，不会改用另一个云服务。

上传前请检查配置中服务商的隐私和留存条款。该许可不控制 AI 提取、分类或同步，处理真实资料前请分别确认这些服务。CLI 的 YAML 配置不会被 Uvicorn 默认工厂自动加载。

```yaml
mineru:
  enabled: true
  allow_cloud_upload: false        # 仅明确同意时设为布尔值 true
  backend: "markitdown"           # 后端: cloud_agent / cloud_v4 / local_cli / local_python / markitdown
  output_format: "markdown"        # 输出格式: markdown / json / text
  extract_images: true
  extract_tables: true
  memory_limit_mb: 2048
  api_token: null                  # API Token
  api_token_env: "MINERU_API_TOKEN"
  api_base_url: "https://mineru.net/api"
  model_version: "vlm"             # 模型版本: pipeline / vlm / MinerU-HTML
  language: "ch"                   # 语言: ch / en
  poll_timeout: 300                # 轮询超时（秒）
  poll_interval: 5                 # 轮询间隔（秒）
  enable_ocr: false                # 启用 OCR
  enable_formula: true             # 启用公式识别
  auto_detect_language: true       # 自动检测语言
  auto_detect_ocr: true            # 自动检测 OCR 需求
  max_pages: 200                   # 最大页数
  max_file_size_mb: 200            # 最大文件大小
  auto_fallback: true              # 自动降级后端
  preferred_backend_for_office: "markitdown"
```

### quality — 质量评分配置

```yaml
quality:
  enabled: true
  low_quality_threshold: 50        # 低质量阈值（0-100）
```

### classifier — 分类配置

```yaml
classifier:
  enabled: true
  use_llm: true                    # 使用 LLM 分类
  fallback_to_rules: true          # 降级到规则分类
  categories:                      # 学科类别列表
    - science
    - medical
    - engineering
    - law
    - economics
    - humanities
    - social_science
    - other
  confidence_threshold: 0.6        # 置信度阈值
  max_research_tags: 5             # 最大研究方向标签数
  default_archive_folder: "未分类"  # 默认归档文件夹
  archive_rules: []                # 归档规则列表
  # archive_rules 示例:
  # - pattern: "medical"
  #   folder: "医学/论文"
```

### obsidian — Obsidian 配置

```yaml
obsidian:
  vault_path: "~/Documents/ObsidianVault"
  output_folder: "文献笔记"
  link_style: "wiki"               # 链接样式: wiki / markdown
  add_frontmatter: true
  add_source_link: true
  update_existing: false
  # 知识图谱设置
  generate_author_pages: true
  generate_topic_pages: true
  generate_journal_pages: true
  generate_year_pages: true
  generate_moc: true               # MOC 索引页
  author_folder: "作者"
  topic_folder: "研究方向"
  journal_folder: "期刊"
  year_folder: "年份"
```

### cleaner — PDF 清洗配置

```yaml
cleaner:
  enabled: true
  watermark_level: 0               # 水印级别: 0=安全, 1=平衡, 2=激进
  watermark_auto_ai_supplement: true
  remove_metadata: true
  rotation_correction: true
  border_cropping: true
  blank_page_removal: true
  blank_page_image_threshold: 0.03
  border_crop_margin: 0.05
  border_dark_threshold: 0.90
```

### format_converter — 格式转换配置

```yaml
format_converter:
  enabled: true
  libreoffice_path: null           # LibreOffice 路径（null 自动检测）
  output_dir: "converted_output"
  fallback_to_stub: true           # 转换失败时使用 stub
```

### validation — 质量校验配置

```yaml
validation:
  enabled: true
  min_pages: 1
  min_file_size_kb: 10
  min_printable_ratio: 0.1
```

### notion_sync — Notion 同步配置

```yaml
notion_sync:
  enabled: false
  api_token: null                  # Notion API Token
  api_token_env: "NOTION_API_TOKEN"
  database_id: null                # Notion 数据库 ID
  sync_fields: {}                  # 字段映射
```

### feishu_sync — 飞书同步配置

```yaml
feishu_sync:
  enabled: false
  app_id: null                     # 飞书 App ID
  app_secret: null                 # 飞书 App Secret
  bitable_app_token: null          # 多维表格 App Token
  bitable_table_id: null           # 多维表格 Table ID
  doc_token: null                  # 文档 Token
  conflict_resolution: "skip"      # 冲突处理: skip / overwrite / duplicate
```

### webhook — Webhook 配置

```yaml
webhook:
  enabled: false
  urls: []                         # Webhook URL 列表
  secret: null                     # 签名密钥
```

### api — API 服务配置

```yaml
api:
  host: "0.0.0.0"
  port: 8000
  auth_token: null                 # 认证 Token
```

### report — 报告配置

```yaml
report:
  enabled: true
  output_dir: "conversion_reports"
  save_individual: true            # 保存单文件报告
  save_summary: true               # 保存汇总报告
```

### scheduler — 定时任务配置

```yaml
scheduler:
  enabled: false
  interval_minutes: 60             # 扫描间隔
  max_consecutive_errors: 5        # 最大连续错误数
```

### language_detector — 语言检测配置

```yaml
language_detector:
  enabled: true
  default_language: "ch"           # 默认语言
  sample_pages: 3                  # 采样页数
  min_chars_per_page: 100          # 最小字符数/页
  min_printable_ratio: 0.3         # 最小可打印字符比例
```

### import_hub — 导入配置

```yaml
import_hub:
  import_dir: "~/Documents/导入"
  auto_detect_format: true
  recursive_scan: true
```

## 环境变量覆盖

所有配置项可通过环境变量覆盖，格式：`SMARTLIT_<SECTION>_<KEY>`

示例：
- `SMARTLIT_AI_MODEL=gpt-4o` → `ai.model = "gpt-4o"`
- `SMARTLIT_API_PORT=9000` → `api.port = 9000`

## 多环境配置

支持 profile 机制，通过 `config.{profile}.yaml` 覆盖默认配置：

```bash
py -3.11 -m smartlit.cli run --config config.default.yaml  # 使用默认配置
```

创建 `config.production.yaml` 覆盖特定配置项。
