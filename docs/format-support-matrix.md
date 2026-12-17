# 格式支持矩阵

## 输入格式

| 格式 | 扩展名 | 处理方式 | 备注 |
|------|--------|----------|------|
| PDF | `.pdf` | 默认本机 MarkItDown | 自动回退不选择云端 |
| Word | `.docx` | 默认本机 MarkItDown 直读 | 保留可提取的正文与表格；不声称原始页码或版式一致 |
| CAJ | `.caj` | 格式转换 → 解析 | 知网专有格式 |
| NH | `.nh` | 格式转换 → 解析 | 知网专有格式 |
| KDH | `.kdh` | 格式转换 → 解析 | 知网专有格式 |
| WD | `.wd` | 诚实标注引导导出 | 万方专有格式，不支持直读 |
| VIP | `.vip` | 诚实标注引导导出 | 维⇠专有格式，不支持直读 |
| RIS | `.ris` | ImportHub 导入 | 文献元数据格式 |
| BibTeX | `.bib` | ImportHub 导入 | LaTeX 文献格式 |
| ENW | `.enw` | ImportHub 导入 | EndNote 导出格式 |
| XML | `.xml` | ImportHub 导入 | MODS / EndNote XML |
| CSV | `.csv` | ImportHub 导入 | 通用表格格式 |

## 文献管理软件对接矩阵

| 软件 | 对接方式 | 可靠性 | 备注 |
|------|----------|--------|------|
| Zotero | SQLite 直读 + RIS/BibTeX 导出 | 高 | 支持 zotero_connector 直连 |
| Mendeley | 引导导出 RIS/BibTeX | 中 | v2+ 无本地 SQLite，需手动导出 |
| EndNote | 引导导出 RIS/BibTeX/XML | 中 | .enl 不能直读 |
| NoteExpress | 引导导出 RIS/XML/CSV | 中 | 支持多种导出格式 |
| 小绿鲸 | 引导导出 RIS/BibTeX | 中 | 需手动导出 |
| Doc2x | JSON/Markdown 直读 | 高 | 结构化输出 |
| Citavi | 引导导出 RIS/BibTeX/XML | 中 | 需手动导出 |
| Paperpile | 引导导出 RIS/BibTeX | 中 | 需手动导出 |
| ReadCube | 引导导出 RIS/BibTeX | 中 | 需手动导出 |
| 万方 | 引导导出 RIS/BibTeX | 中 | .wd 不能直读 |
| 维普 | 引导导出 RIS/BibTeX | 中 | .vip 不能直读 |

## 水印策略

| 级别 | 名称 | 说明 | 风险 |
|------|------|------|------|
| L0 | 安全 | 仅去除明确的水印图层 | 低 |
| L1 | 平衡 | 去除水印 + 清理常见水印文字 | 中 |
| L2 | 激进 | 更激进的水印移除（实验性） | 高 |
| AI | AI 后处理 | 提示词中忽略水印文字 | 低 |

推荐使用 L1（平衡）+ AI 后处理组合。

## PDF 解析后端

选择云端还需显式设置 `mineru.allow_cloud_upload: true`。自动回退仅使用本机后端。

| 后端 | 类型 | 说明 |
|------|------|------|
| cloud_agent | 云端 | MinerU Agent API |
| cloud_v4 | 云端 | MinerU v4 API |
| local_cli | 本地 | magic-pdf CLI 工具 |
| local_python | 本地 | Python 库直接调用 |
| markitdown | 本地 | Microsoft MarkItDown（默认，文本型 PDF、DOCX） |

## OCR 自动启用

检测到以下情况时会请求 OCR，但实际识别需另配支持 OCR 的后端：
- 每页平均字符数 < min_chars_per_page
- 可打印字符比例 < min_printable_ratio

适用场景：扫描版 PDF、图片型 PDF。

默认 Office 后端对 DOCX 不经 PDF 转换、PDF 清洗或 PDF 大小阈值。检索指向原 DOCX 文献条目，不能从重排的 Word 文档推测固定页码。
