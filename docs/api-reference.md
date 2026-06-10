# API 参考

SmartLit 提供 RESTful API（基于 FastAPI），默认运行在 `http://localhost:8000`。

## 认证

配置 `api.auth_token` 后，写入类端点需要在请求头中携带：

```
Authorization: Bearer <token>
```

读取类端点（GET）默认不需要认证。

## 端点列表

### 系统

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| GET | `/stats` | 统计信息（总记录数、状态分布） |
| GET | `/config` | 当前配置（敏感字段脱敏） |
| POST | `/config/validate` | 配置校验 |

### 文献处理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/process` | 处理单个文件 |
| POST | `/process/batch` | 批量处理 |
| GET | `/status/{file_id}` | 查询处理状态 |
| GET | `/records` | 列出所有记录（支持分页和状态过滤） |
| GET | `/export/{format}` | 导出记录（json/csv/ris） |
| GET | `/report/{file_id}` | 获取转换报告 |

### 流水线控制

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/pipeline/status` | 流水线状态 |
| POST | `/pipeline/pause` | 暂停流水线 |
| POST | `/pipeline/resume` | 恢复流水线 |
| POST | `/pipeline/stop` | 停止流水线 |

### 分类

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/records/{file_id}/classify` | 分类单篇文献 |
| POST | `/classify/batch` | 批量分类 |
| GET | `/classify/status` | 分类统计 |

### 导入

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/import/scan` | 扫描导入目录 |
| GET | `/import/guides` | 列出所有导入指南 |
| GET | `/import/guide/{name}` | 获取指定工具的导出指南 |

### 同步

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/sync/status` | 同步状态 |
| POST | `/sync/test` | 测试同步连接 |
| POST | `/records/{file_id}/sync` | 同步单篇文献 |

### 提示词

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/prompts` | 列出提示词模板 |
| POST | `/prompts/generate` | 生成提示词 |
| POST | `/prompts/improve` | 改进提示词 |
| GET | `/prompts/validate` | 校验提示词 |

### Obsidian

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/obsidian/build-graph` | 构建知识图谱 |

### 监控

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/scheduler/status` | 定时任务状态 |
| POST | `/watch/start` | 启动文件监控 |
| POST | `/watch/stop` | 停止文件监控 |

## 请求/响应示例

### 处理单个文件

```bash
curl -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/path/to/paper.pdf"}'
```

### 查询记录

```bash
curl "http://localhost:8000/records?page=1&page_size=10&status=completed"
```

### 批量分类

```bash
curl -X POST http://localhost:8000/classify/batch
```

## 错误码

| 状态码 | 说明 |
|--------|------|
| 200 | 成功 |
| 400 | 请求参数错误 |
| 401 | 未认证（需要 auth_token） |
| 404 | 资源不存在 |
| 422 | 请求体校验失败 |
| 500 | 服务器内部错误 |
