# 系统架构

## 概述

SmartLit 是一个模块化的学术文献处理系统，采用 9 阶段流水线架构，支持多格式输入、AI 驱动的知识提取和多端同步。

## 流水线架构

```
┌─────────────┐
│   Scanner   │  扫描目录，发现新文件
└──────┬──────┘
       ▼
┌─────────────┐
│    Dedup    │  基于 SHA256 去重
└──────┬──────┘
       ▼
┌─────────────────────┐
│ Stage 1: Convert    │  格式转换（非PDF → PDF）
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 2: Validate   │  质量校验（页数/大小/文本）
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 3: Clean      │  PDF 清洗（水印/旋转/裁剪）
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 4: Lang/OCR   │  语言检测 + OCR 自动启用
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 5: Parse      │  PDF 解析（MinerU 5后端降级）
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 6: Extract    │  AI 提取（LiteLLM+Instructor）
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 7: Quality    │  质量评分（6维 0-100）
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 8: Classify   │  分类（学科+标签+归档）
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ Stage 9: Save+Sync  │  Obsidian 保存 + 多端同步
└──────┬──────────────┘
       ▼
┌─────────────┐
│  Database   │  SQLite 状态持久化
└─────────────┘
```

## 核心模块

### Pipeline (`pipeline.py`)

流水线编排器，负责协调所有阶段的执行。支持：
- 顺序/并发处理（ThreadPoolExecutor）
- 批处理（batch_size 控制内存）
- 暂停/恢复/停止（PipelineController）
- 断点续传（resume 模式）

### Scanner (`scanner.py`)

递归扫描目录，按扩展名和忽略模式过滤文件。

### FormatConverter (`format_converter.py`)

非 PDF 格式转换为 PDF。支持 LibreOffice 和 stub 降级。

### QualityValidator (`quality_validator.py`)

转换后的质量校验：页数、文件大小、文本可读性。

### PDFCleaner (`pdf_cleaner.py`)

PDF 清洗：水印去除（三级策略）、旋转校正、边框裁剪、空白页移除。

### LanguageDetector (`language_detector.py`)

语言检测（中/英/混合）和 OCR 需求判断。基于字符统计和 langdetect。

### PDFProcessor (`pdf_processor.py`)

PDF 解析，封装 MinerU 5 种后端，支持自动降级。

### AIEngine (`ai_engine.py`)

AI 知识提取引擎。基于 LiteLLM + Instructor，支持：
- 结构化输出（ExtractedKnowledge）
- 结果缓存
- 模型降级链（ModelFallbackChain）
- 提示词优化

### QualityAssessor (`quality.py`)

6 维质量评分：摘要(20) + 发现(25) + 方法(15) + 引用(15) + 完整性(15) + 相关性(10) = 100

### DocumentClassifier (`classifier.py`)

智能分类，支持三种模式：
- LLM: LLM 分类
- Rule: 关键词规则匹配
- Ensemble: LLM + 规则加权

扩展功能：
- classify_with_tags(): 分类 + 研究方向标签
- batch_classify(): 批量分类
- fuzzy_classify(): 模糊匹配（Jaccard 相似度）
- archive_rules: 归档规则

### ObsidianWriter (`obsidian_output.py`)

Obsidian 输出：
- 文献笔记（frontmatter + 正文）
- 知识图谱（作者/研究方向/期刊/年份聚合页）
- MOC 索引页

### SyncManager (`sync/__init__.py`)

多端同步管理器：
- Obsidian（原生）
- Notion（API）
- 飞书（文档 + 多维表格，含冲突处理）
- Webhook

### Database (`db.py`)

SQLite 状态数据库，存储 LiteratureRecord。支持 migration 自动添加新列。

### Config (`config.py`)

配置系统：
- Pydantic 模型校验
- 环境变量覆盖
- 多环境 profile
- 配置校验（validate_config）

## 数据流

```
文件系统 → Scanner → Database(去重) → Pipeline
                                         │
                    ┌────────────────────┘
                    ▼
              FormatConverter → QualityValidator → PDFCleaner
                    │
                    ▼
              LanguageDetector → PDFProcessor → AIEngine
                    │
                    ▼
              QualityAssessor → DocumentClassifier
                    │
                    ▼
              ObsidianWriter → SyncManager → [Obsidian, Notion, 飞书, Webhook]
                    │
                    ▼
              Database (状态更新)
```

## 扩展点

| 扩展点 | 接口 | 说明 |
|--------|------|------|
| 新格式导入 | 继承 BaseImporter | 添加到 IMPORTERS 列表 |
| 新 PDF 后端 | 扩展 PDFProcessor | 添加到后端降级链 |
| 新同步目标 | 扩展 SyncManager | 添加新的 sync 方法 |
| 新分类方法 | 扩展 DocumentClassifier | 添加新的 classify 分支 |
| 新评分维度 | 扩展 QualityAssessor | 添加新的 _score_* 方法 |

## 技术栈

| 组件 | 技术 |
|------|------|
| 语言 | Python 3.11 |
| Web 框架 | FastAPI |
| 数据库 | SQLite |
| AI 框架 | LiteLLM + Instructor |
| PDF 解析 | MinerU / pypdf / PyMuPDF |
| 模型校验 | Pydantic v2 |
| CLI | Typer + Rich |
| 模板 | Jinja2（可选） |
| 配置 | YAML + 环境变量 |
