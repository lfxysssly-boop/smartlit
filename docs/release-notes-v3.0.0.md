# SmartLit v3.0.0 发布说明

发布日期: 2026-06-09

## 版本亮点

SmartLit 3.0 是一个里程碑版本，从基础的 PDF 处理工具升级为完整的学术文献智能处理系统。

### 核心升级

- **9 阶段流水线**: 扫描 → 去重 → 格式转换 → 质量校验 → PDF清洗 → 语言/OCR检测 → PDF解析 → AI提取 → 质量评分 → 分类 → Obsidian保存 → 多端同步
- **28 个 CLI 命令**: 覆盖文献处理、分类、导入、提示词、配置、Obsidian 等全部功能
- **31 个 API 端点**: 完整的 RESTful API，支持所有 CLI 功能
- **933 个测试**: 包含 61 个端到端场景测试，全部通过

### 新功能

**Phase 1 — 流水线重构**
- 质量评分接入流水线（6 维自动评分）
- 结构化输出默认启用
- Stage 编号规范化（1-9 连续编号）
- 转换报告增强（AI 调用/资源消耗/时间线）

**Phase 2 — 兼容性增强**
- 11 种文献管理软件对接（Zotero/Mendeley/EndNote/NoteExpress/小绿鲸/doc2x/Citavi/Paperpile/ReadCube/万方/维普）
- ImportHub 统一导入中心（自动格式检测/递归扫描）
- 水印三级策略 + AI 后处理
- collect 命令（单次/定期收集）
- 提示词四种获取方式

**Phase 3 — 分类与同步**
- 智能分类（学科 + 研究方向标签 + 归档规则 + 模糊匹配）
- 批量分类 + reclassify 命令
- Obsidian 知识图谱（作者/研究方向/期刊/年份聚合页 + MOC 索引）
- 飞书同步（文档 + 多维表格，含冲突处理）
- CLI ↔ API 全对应

**Phase 4 — 稳定性验收**
- 61 个端到端场景测试
- 完整文档体系（README/API/CLI/格式/配置/架构）
- 版本号更新至 3.0.0

### 已知限制

- Python 3.14 与 pydantic 不兼容，必须使用 py -3.11
- test_markdown_converter.py 存在预已知的 hang 问题
- SQLite 在高并发写入场景下有事务限制
- PyMuPDF 为可选依赖

### 升级指南

从 v0.1.0 升级到 v3.0.0:

1. 更新代码: `git pull`
2. 更新依赖: `py -3.11 -m pip install -e .`
3. 数据库会自动 migration（新增列）
4. 配置文件新增字段使用默认值，无需手动修改
5. 运行测试确认: `py -3.11 -m pytest tests/ --tb=no -q --ignore=tests/test_markdown_converter.py`

### 下一步

- **V4**: Web UI（Gradio）、ChromaDB 向量索引、RAG 证据检索、Discussion/综述生成
