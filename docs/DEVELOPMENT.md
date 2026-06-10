# SmartLit v4.0 — Development Guide

## Python Version Requirement

**Python 3.11 is required.** The system default (Python 3.14) is incompatible with `pydantic`.

All Python commands must use `py -3.11`:

```bash
py -3.11 -m pip install -r requirements.txt
py -3.11 -m smartlit serve
py -3.11 -m pytest tests/
```

## Backend Development

### Install Dependencies

```bash
py -3.11 -m pip install -r requirements.txt
```

### Run Backend in Dev Mode

```bash
py -3.11 -m smartlit serve
```

This starts the FastAPI server on `http://127.0.0.1:2659/` with:
- API endpoints at `/api/*`
- OpenAPI docs at `/docs`
- WebSocket progress at `/ws/progress`
- Static frontend served from `web/dist/`

### Hot Reload

FastAPI runs with auto-reload in development. Edit Python files and the server restarts automatically.

## Frontend Development

### Install Frontend Dependencies

```bash
cd web
npm install
cd ..
```

### Run Frontend Dev Server

```bash
cd web
npm run dev
```

The Vite dev server starts on `http://localhost:5173/` with a proxy to the backend at port 2659.

### Build Frontend for Production

```bash
cd web
npm run build
cd ..
```

Output goes to `web/dist/` and is served by FastAPI.

### Tech Stack

- React 19 + TypeScript
- TailwindCSS
- Vite (build tool)
- 8 tab pages in `web/src/components/`

## Running Tests

```bash
py -3.11 -m pytest tests/ --tb=no -q --ignore=tests/test_markdown_converter.py
```

> **Note:** `tests/test_markdown_converter.py` is excluded because it hangs indefinitely. Do not run it without a timeout.

### Test File Count

There are 70+ test files covering:
- Unit tests per module (e.g., `test_db.py`, `test_classifier.py`)
- Integration tests (`test_integration.py`, `test_e2e_scenarios.py`)
- Phase-specific tests (`test_phase3_api.py`, `test_phase4_integration.py`)
- API tests (`test_api.py`, `test_api_complete.py`)

## Project Structure

```
文献解析综述库/
├── smartlit/                  # Python backend package
│   ├── api.py                 # FastAPI HTTP API (37+ endpoints)
│   ├── pipeline.py            # Core processing pipeline
│   ├── pipeline_controller.py # Pipeline pause/resume/stop
│   ├── rag_engine.py          # RAG with anti-hallucination
│   ├── synthesis_engine.py    # Knowledge synthesis (4 types)
│   ├── llm_utils.py           # Shared LLM utilities
│   ├── vector_store.py        # ChromaDB integration
│   ├── config.py              # Configuration management
│   ├── db.py                  # SQLite database
│   ├── models.py              # Data models
│   ├── scanner.py             # File scanner
│   ├── importer.py            # Import hub
│   ├── format_converter.py    # Multi-format conversion
│   ├── pdf_cleaner.py         # PDF cleaning
│   ├── pdf_processor.py       # PDF processing
│   ├── language_detector.py   # Language/OCR detection
│   ├── quality_validator.py   # Quality validation
│   ├── classifier.py          # Document classification
│   ├── obsidian_output.py     # Obsidian note generation
│   ├── exporter.py            # BibTeX/RIS/CSV/JSON export
│   ├── watcher.py             # Filesystem watcher
│   ├── scheduler.py           # Background scheduler
│   ├── cache.py               # Caching layer
│   ├── errors.py              # Error definitions
│   ├── prompt_manager.py      # Prompt template management
│   ├── prompt_optimizer.py    # Prompt optimization
│   ├── structured_output.py   # Structured LLM output
│   └── cli.py                 # CLI entry point
├── web/                       # React frontend
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/        # 8 tab pages
│   │   └── ...
│   ├── dist/                  # Built frontend
│   ├── package.json
│   └── vite.config.ts
├── tests/                     # 70+ test files
├── prompts/                   # Prompt templates
├── docs/                      # Documentation
├── config.default.yaml        # Default configuration
├── smartlit.db                # SQLite database
├── chroma_db/                 # ChromaDB vector store
├── cleaned_output/            # Cleaned PDFs
├── converted_output/          # Converted files
├── parsed_output/             # Parsed results
├── requirements.txt           # Python dependencies
└── pyproject.toml             # Project metadata
```

## Key Constraints

| Constraint | Detail |
|-----------|--------|
| **Port** | Server runs on port `2659` (hardcoded default in `config.default.yaml`) |
| **Python version** | Must use `py -3.11` — Python 3.14 breaks pydantic |
| **Hanging test** | `tests/test_markdown_converter.py` hangs — always `--ignore` it |
| **Frontend build** | Must run `npm run build` in `web/` before backend serves the UI |
| **SQLite** | Single-file database at `smartlit.db` — no external DB needed |
| **ChromaDB** | Vector store at `chroma_db/` — created on first index build |
| **Auth** | Optional — set `api.auth_token` in config to enable Bearer auth |
| **API prefix** | All endpoints mirrored under `/api/` prefix for frontend compatibility |

## Configuration

Edit `config.default.yaml` or set environment variables. Key sections:

```yaml
api:
  port: 2659
  allow_origins: ["*"]

ai:
  model: gpt-4o-mini
  api_key_env: OPENAI_API_KEY

database:
  path: smartlit.db

obsidian:
  vault_path: /path/to/vault

vector_store:
  path: chroma_db
  enabled: true
```

## Common Workflows

### Full dev cycle

```bash
# Terminal 1: Backend
py -3.11 -m smartlit serve

# Terminal 2: Frontend (with proxy)
cd web && npm run dev
```

### Run specific test

```bash
py -3.11 -m pytest tests/test_classifier.py -v
```

### Rebuild vector index

```bash
curl -X POST http://127.0.0.1:2659/api/index/rebuild
```
