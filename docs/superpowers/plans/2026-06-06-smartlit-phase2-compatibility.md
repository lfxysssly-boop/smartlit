# SmartLit Phase 2: 格式兼容与体验提升 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan.

---

## 上下文继承（从 Phase 1 完整继承）

### 项目概述
SmartLit 学术文献智能处理系统。核心链路：PDF → MinerU解析 → AI提取 → Obsidian笔记。

### Phase 1 已完成（14个提交，23个测试通过）
- 配置系统 (Pydantic v2 + YAML)
- SQLite状态数据库 (SHA256去重)
- 文件扫描 (递归+过滤)
- PDF解析 (MinerU Cloud API + 自动分块)
- AI引擎 (桩代码，待接入)
- Obsidian输出 (Markdown+frontmatter+wiki链接)
- Pipeline编排 (5阶段串接)
- CLI (run/status/init)

### 关键技术决策
1. MinerU 用 Cloud API（本地依赖链太复杂）
   - Agent API（免token）：10MB/20页，超限自动分块
   - v4 API（需token）：200MB/200页
   - 许可证：v3.1.0+ Apache 2.0 自定义，商业友好
2. Python 3.11（py -3.11）
3. 所有外部API调用必须mock

### 运行测试
cd C:\Users\庸\Documents\文献解析综述库 && py -3.11 -m pytest tests/ -v

---

## Phase 2 任务列表

### Task 11: Zotero自动对接
- smartlit/zotero_connector.py + tests
- 自动发现Zotero SQLite数据库，读取PDF路径和元数据
- 双路径：自动读取优先，失败引导手动导出

### Task 12: 格式转换（3层降级）
- smartlit/format_converter.py + tests
- CAJ/NH/KDH/DOCX → PDF
- 降级：原生解析 → 虚拟打印 → 人工标记
- 风险R1：不承诺100%支持

### Task 13: PDF清洗
- smartlit/pdf_cleaner.py + tests
- 密码移除 → 旋转校正 → 水印处理（三级） → 元数据清理
- 风险R2：默认最安全模式

### Task 14: AI调用缓存 + Token预算
- smartlit/cache.py + 修改ai_engine.py + tests
- 缓存键：文献ID+模型+提示词哈希+粒度
- SQLite存储，永久TTL
- 默认只提取摘要，全文需显式开启

### Task 15: 文件监控
- smartlit/watcher.py + 修改cli.py
- watchdog监控目录，新文件自动处理
- 防抖：延迟2秒确认写入完成

### Task 16: 接入真实LLM（最后做）
- 修改ai_engine.py，替换_call_llm桩
- LiteLLM统一接口 + Instructor强制Schema
- API Key从环境变量读取
- 已有配置项：AIConfig.model/api_base/api_key_env

---

## 建议执行顺序
1. Task 14 (缓存) → 基础设施
2. Task 16 (真实LLM) → 核心能力
3. Task 13 (PDF清洗) → 质量提升
4. Task 12 (格式转换) → 格式扩展
5. Task 11 (Zotero) → 用户体验
6. Task 15 (监控) → 自动化

## 风险登记册
R1 CAJ兼容性差(致命) | R2 水印误伤(中等) | R3 API成本爆炸(致命)
R4 软件库版本升级(中等) | R5 AI虚假引用(致命) | R6 MinerU大文件OOM(已解决)

## 环境
- Python: py -3.11
- MinerU: Cloud API (backend="cloud_agent")
- Git: C:\Users\庸\Documents\文献解析综述库
- Windows: CLI避免emoji，注意GBK编码
