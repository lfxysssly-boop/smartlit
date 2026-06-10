# CLI 参考

SmartLit CLI 通过 `py -3.11 -m smartlit.cli` 调用，共 28 个命令。

## 核心命令

### run

处理文献文件或目录。

```bash
py -3.11 -m smartlit.cli run [OPTIONS]
```

| 参数 | 说明 |
|------|------|
| `--file PATH` | 处理单个文件 |
| `--dir PATH` | 处理目录下所有文件 |
| `--config PATH` | 配置文件路径（默认: config.default.yaml） |
| `--resume` | 从上次中断处继续 |
| `--batch-size N` | 批处理大小 |

### status

查看系统状态。

```bash
py -3.11 -m smartlit.cli status [--config PATH]
```

### init

初始化配置文件。

```bash
py -3.11 -m smartlit.cli init [--output PATH]
```

### check

检查系统依赖和配置。

```bash
py -3.11 -m smartlit.cli check [--config PATH]
```

### stats

显示统计信息。

```bash
py -3.11 -m smartlit.cli stats [--config PATH]
```

### report

生成或查看转换报告。

```bash
py -3.11 -m smartlit.cli report [FILE_ID] [--config PATH]
```

### clean

清理临时文件和缓存。

```bash
py -3.11 -m smartlit.cli clean [--config PATH]
```

### export

导出记录。

```bash
py -3.11 -m smartlit.cli export [--format json|csv|ris] [--config PATH]
```

## 分类命令

### classify

分类单篇文献。

```bash
py -3.11 -m smartlit.cli classify --file PATH [--config PATH]
```

### reclassify

批量重新分类已入库文献。

```bash
py -3.11 -m smartlit.cli reclassify [OPTIONS]
```

| 参数 | 说明 |
|------|------|
| `--force` | 强制重新分类已分类文献 |
| `--category NAME` | 只重新分类指定学科 |
| `--fuzzy / --no-fuzzy` | 启用/禁用模糊匹配 |

## 导入命令

### import file

导入单个文件（RIS/BibTeX/XML/CSV）。

```bash
py -3.11 -m smartlit.cli import file PATH [--config PATH]
```

### import dir

扫描目录并批量导入。

```bash
py -3.11 -m smartlit.cli import dir [PATH] [--config PATH]
```

### import guide

显示文献管理工具的导出指南。

```bash
py -3.11 -m smartlit.cli import guide NAME
```

支持的工具: mendeley / endnote / wanfang / weipu / noteexpress / zotero / xiaolvjing / doc2x / citavi / paperpile / readcube

### import stats

显示导入器信息。

```bash
py -3.11 -m smartlit.cli import stats [--config PATH]
```

## 提示词命令

### prompts

列出提示词模板。

```bash
py -3.11 -m smartlit.cli prompts [--config PATH]
```

### prompts-generate

生成学科提示词。

```bash
py -3.11 -m smartlit.cli prompts-generate --discipline NAME [--config PATH]
```

### prompts-improve

改进现有提示词。

```bash
py -3.11 -m smartlit.cli prompts-improve --template PATH [--config PATH]
```

### prompts-validate-all

校验所有提示词模板。

```bash
py -3.11 -m smartlit.cli prompts-validate-all [--config PATH]
```

## 配置命令

### config

显示当前配置。

```bash
py -3.11 -m smartlit.cli config [--config PATH]
```

### config-validate

校验配置文件。

```bash
py -3.11 -m smartlit.cli config-validate [--config PATH]
```

### config-diff

比较配置差异。

```bash
py -3.11 -m smartlit.cli config-diff [--config PATH]
```

## Obsidian 命令

### obsidian-build-graph

构建/更新 Obsidian 知识图谱。

```bash
py -3.11 -m smartlit.cli obsidian-build-graph [--config PATH]
```

生成内容:
- 作者聚合页
- 研究方向聚合页
- 期刊聚合页
- 年份聚合页
- MOC 索引页

## 定时任务命令

### schedule start

启动定时扫描。

```bash
py -3.11 -m smartlit.cli schedule start [--interval MINUTES] [--config PATH]
```

### schedule status

查看定时任务状态。

```bash
py -3.11 -m smartlit.cli schedule status [--config PATH]
```

## 监控命令

### watch

启动文件监控。

```bash
py -3.11 -m smartlit.cli watch [--config PATH]
```

## 收集命令

### collect

单次或定期收集新文件。

```bash
py -3.11 -m smartlit.cli collect [--config PATH]
```

## 同步命令

### guide

显示文献管理软件的导出指南。

```bash
py -3.11 -m smartlit.cli guide NAME
```
