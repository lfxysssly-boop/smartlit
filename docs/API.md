# SmartLit v4.0 — API Reference

Base URL: `http://127.0.0.1:2659`

All endpoints are also available under the `/api/` prefix (e.g., `/api/health`).
Interactive OpenAPI docs: `http://127.0.0.1:2659/docs`

Authentication: If `api.auth_token` is configured, include `Authorization: Bearer <token>` header on protected endpoints.

---

## Health & Status

### `GET /health`

Health check with version info.

**Response:**
```json
{ "status": "ok", "version": "4.0.0", "python": "3.11.x", "dependencies": { ... } }
```

### `GET /stats`

Library statistics — total records, status breakdown, category distribution.

**Response:**
```json
{
  "success": true,
  "data": {
    "total_records": 42,
    "status_counts": {"completed": 30, "failed": 2, "pending": 10},
    "categories": {"Machine Learning": 15, "NLP": 10}
  }
}
```

### `GET /logs`

Return recent log entries.

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `n` | int | 50 | Number of entries (1–500) |

**Response:**
```json
{ "success": true, "data": { "logs": [...] } }
```

---

## Literature Processing

### `POST /process`

Process a single file through the full pipeline.

**Auth:** Required

**Request body:**
```json
{ "file_path": "/path/to/paper.pdf", "resume": false }
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `file_path` | string | — | Absolute path to the file |
| `resume` | bool | `false` | Resume from last checkpoint |

**Response:**
```json
{ "success": true, "data": { "file_id": "abc123", "status": "completed" } }
```

### `POST /process/batch`

Submit multiple files for batch processing.

**Auth:** Required

**Request body:**
```json
{ "file_paths": ["/path/a.pdf", "/path/b.docx"], "resume": false }
```

**Response:**
```json
{
  "status": "completed",
  "submitted": 2,
  "results": [
    { "file_path": "/path/a.pdf", "status": "submitted", "stats": { ... } },
    { "file_path": "/path/b.docx", "status": "not_found" }
  ]
}
```

### `GET /status/{file_id}`

Get processing status for a specific file.

**Auth:** Required

**Response:**
```json
{
  "file_id": "abc123",
  "status": "completed",
  "title": "Paper Title",
  "error_message": null
}
```

### `GET /report/{file_id}`

Get the conversion report for a processed file.

**Response:**
```json
{ "success": true, "data": { ... } }
```

---

## Pipeline Control

### `POST /pipeline/pause`

Pause the running pipeline.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "status": "paused" } }
```

### `POST /pipeline/resume`

Resume a paused pipeline.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "status": "resumed" } }
```

### `POST /pipeline/stop`

Stop the running pipeline.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "status": "stopped" } }
```

### `GET /pipeline/status`

Get current pipeline state.

**Response:**
```json
{ "state": "no_controller" }
```
or
```json
{ "success": true, "data": { ... } }
```

---

## Records & Library

### `GET /records`

List records with pagination and optional status filter.

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `page` | int | 1 | Page number (≥ 1) |
| `page_size` | int | 20 | Items per page (1–100) |
| `status` | string | — | Filter by status (e.g., `completed`, `failed`) |

**Auth:** Required

**Response:**
```json
{
  "records": [
    { "file_id": "abc", "title": "...", "authors": "...", "year": 2024, "status": "completed", "error_message": null }
  ],
  "total": 42,
  "page": 1,
  "page_size": 20
}
```

### `GET /export/{format}`

Export all records. Supported formats: `bibtex`, `ris`, `csv`, `json`.

**Auth:** Required

**Response:** File download with appropriate `Content-Type` header.

---

## File Watching

### `POST /watch/start`

Start filesystem watcher for auto-import.

**Auth:** Required

**Response:**
```json
{ "status": "started", "scan_dir": "/path/to/scan" }
```
or `{ "status": "already_running" }`

### `POST /watch/stop`

Stop filesystem watcher.

**Auth:** Required

**Response:**
```json
{ "status": "stopped" }
```
or `{ "status": "not_running" }`

---

## Import

### `POST /import/scan`

Trigger an import scan of the configured scan directory.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { ... } }
```

### `GET /import/guides`

List available import guides.

**Response:**
```json
{ "success": true, "data": { "guides": ["pdf", "bibtex", "ris", "zotero"] } }
```

### `GET /import/guide/{name}`

Get a specific import guide by name.

**Response:**
```json
{ "success": true, "data": { "name": "pdf", "guide": "Place PDF files in scan directory" } }
```

---

## Classification

### `POST /records/{file_id}/classify`

Classify a single record.

**Auth:** Required

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `force` | bool | `false` | Force re-classification |

**Response:**
```json
{ "success": true, "data": { "category": "Machine Learning", "method": "llm", "confidence": 0.92 } }
```

### `POST /classify/batch`

Batch classify all unclassified records.

**Auth:** Required

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `force` | bool | `false` | Force re-classification of all |

**Response:**
```json
{ "success": true, "data": { "total": 20, "classified": 18 } }
```

### `GET /classify/status`

Get classification status summary.

**Response:**
```json
{
  "success": true,
  "data": {
    "total": 42,
    "classified": 35,
    "unclassified": 7,
    "categories": { "Machine Learning": 15, "NLP": 10, "Physics": 10 }
  }
}
```

---

## RAG & Synthesis

### `POST /rag/query`

RAG question-answering with anti-hallucination.

**Auth:** Required

**Request body:**
```json
{
  "question": "What are the main approaches to X?",
  "scope": "all",
  "top_k": 5,
  "include_sources": true
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `question` | string | — | The question to answer (required) |
| `scope` | string | `"all"` | Search scope |
| `top_k` | int | `5` | Number of results |
| `include_sources` | bool | `true` | Include source citations |

**Response:**
```json
{ "success": true, "data": { "answer": "...", "sources": [...] } }
```

### `GET /rag/query`

Stub — returns `501 Not Implemented`. Use `POST` instead.

### `GET /rag/review/{query_id}`

RAG review — placeholder, returns `501`.

### `POST /synthesis/generate`

Generate academic synthesis from selected literature.

**Auth:** Required

**Request body:**
```json
{
  "file_ids": ["abc", "def"],
  "type": "literature_review",
  "language": "zh",
  "length": "standard",
  "verify_citations": true
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `file_ids` | string[] | — | Record IDs to include (required) |
| `type` | string | `"literature_review"` | Synthesis type |
| `language` | string | `"zh"` | Output language (`zh` or `en`) |
| `length` | string | `"standard"` | Length preset |
| `verify_citations` | bool | `true` | Enable citation verification |

**Response:**
```json
{ "success": true, "data": { "content": "...", "citations": [...] } }
```

### `GET /synthesis/types`

List available synthesis types.

**Response:**
```json
{
  "success": true,
  "data": {
    "types": [
      { "id": "research_status", "label": "研究现状综述", "description": "Overview of current research status" },
      { "id": "method_comparison", "label": "方法论对比", "description": "Cross-literature methodology comparison" },
      { "id": "literature_review", "label": "文献综述", "description": "Comprehensive literature review" },
      { "id": "gap_analysis", "label": "研究空白分析", "description": "Research gap and future direction analysis" }
    ]
  }
}
```

---

## Vector Index

### `POST /index/rebuild`

Rebuild the ChromaDB vector index from all completed records.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "rebuilt": 30 } }
```

### `GET /index/status`

Get vector store index status.

**Response:**
```json
{ "success": true, "data": { "enabled": true, "count": 150, "collection": "smartlit" } }
```

---

## Prompts

### `GET /prompts`

List prompt templates.

**Response:**
```json
{ "success": true, "data": { "templates": [...] } }
```

### `POST /prompts/generate`

Generate an optimized prompt.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "prompt": "..." } }
```

### `POST /prompts/improve`

Improve an existing prompt.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "improved": true } }
```

### `GET /prompts/validate`

Validate all prompt templates.

**Response:**
```json
{ "success": true, "data": { "results": { "valid": true, "issues": [] } } }
```

---

## Configuration

### `GET /config`

Get current configuration (sensitive fields masked).

**Response:**
```json
{ "success": true, "data": { "api": { ... }, "ai": { "api_key": "***" } } }
```

### `POST /config/validate`

Validate current configuration.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "valid": true, "warnings": [], "errors": [] } }
```

---

## Sync & Export

### `POST /records/{file_id}/sync`

Sync a single record to Obsidian.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "synced": true, "path": "/vault/notes/Paper.md" } }
```

### `POST /obsidian/build-graph`

Build or update the Obsidian knowledge graph.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "notes": 30, "links": 120 } }
```

### `GET /sync/status`

Get sync service status (Notion, Webhook, Feishu).

**Response:**
```json
{
  "notion": { "enabled": false, "status": "not_configured" },
  "webhook": { "enabled": false, "status": "not_configured" },
  "feishu": { "enabled": false, "status": "not_configured" }
}
```

### `POST /sync/test`

Test sync connection.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "connected": false, "message": "No sync service configured" } }
```

### `GET /scheduler/status`

Get scheduler status.

**Response:**
```json
{ "enabled": false, "running": false, "max_consecutive_errors": 3, "jobs": [] }
```

---

## System

### `POST /auth/refresh`

Refresh authentication token. Returns `501` if auth is not configured.

**Auth:** Required

**Response:**
```json
{ "success": true, "data": { "token": "new_token_here", "ttl_minutes": 60 } }
```

### `WebSocket /ws/progress`

Real-time pipeline progress. Sends JSON updates every 2 seconds.

**Messages received:**
```json
{
  "type": "progress",
  "counts": {"completed": 30, "failed": 2, "pending": 10},
  "total": 42
}
```
