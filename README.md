# SmartLit v4.0

Academic Literature Intelligent Processing System

SmartLit automates the full lifecycle of academic literature: scanning, deduplication, format conversion, quality validation, PDF cleaning, language/OCR detection, parsing, AI extraction, quality assessment, classification, Obsidian export, and multi-target sync.

## Features

- **9-Stage Automated Pipeline**: scan+dedup → convert → validate → clean → detect → parse → extract → assess → classify → save+sync
- **RAG Question-Answering**: 4-layer Self-RAG with retrieval decision, relevance verification, fact verification, and usefulness check
- **Knowledge Synthesis**: 4 types of academic synthesis with citation verification
- **Multi-format Support**: PDF, Word, LaTeX, Markdown, HTML
- **Obsidian Integration**: Auto-generate structured notes with metadata
- **Vector Search**: ChromaDB-backed semantic search
- **Real-time Progress**: WebSocket pipeline monitoring
- **Web UI**: React 19 + TypeScript + TailwindCSS dashboard

## Quick Start

### Prerequisites

- Python 3.10 - 3.13 (recommended: 3.11; Python 3.14 is not yet supported due to dependency compatibility)
- Node.js 18+
- Git

### Installation

```bash
# Clone the repository
git clone <repo-url>
cd smartlit

# Install Python dependencies
pip install -e .

# Install frontend dependencies
cd web && npm install && cd ..

# Build frontend
cd web && npm run build && cd ..
```

### Running

```bash
# Start the server
smartlit run

# Open the web UI (requires frontend build)
# http://127.0.0.1:2659/
```

### Running Tests

```bash
pip install -e ".[dev]"
pytest tests/
```

## Configuration

Edit `config.default.yaml` or set environment variables. Key settings:

| Setting | Default | Description |
|---------|---------|-------------|
| `api.port` | 2659 | Server port |
| `api.allow_origins` | ["*"] | CORS allowed origins |
| `ai.model` | gpt-4o-mini | Default LLM model |
| `ai.api_key_env` | OPENAI_API_KEY | Environment variable for API key |
| `database.path` | smartlit.db | SQLite database path |
| `obsidian.vault_path` | — | Obsidian vault directory |

## API Reference

Interactive API docs available at `http://127.0.0.1:2659/docs` (OpenAPI).

Key endpoints:
- `GET /api/health` — Health check with version
- `GET /api/stats` — Library statistics
- `GET /api/records` — List all records
- `POST /api/process` — Process a single file
- `POST /api/rag/query` — RAG question-answering
- `POST /api/synthesis/generate` — Generate synthesis
- `GET /api/synthesis/types` — List synthesis types
- `WebSocket /ws/progress` — Real-time pipeline progress

## Architecture

```
smartlit/           # Python backend (FastAPI)
├── api.py          # HTTP API (37+ endpoints)
├── pipeline.py     # Core processing pipeline
├── rag_engine.py   # RAG with anti-hallucination
├── synthesis_engine.py  # Knowledge synthesis
├── llm_utils.py    # Shared LLM utilities
├── vector_store.py # ChromaDB integration
├── config.py       # Configuration management
├── db.py           # SQLite database
└── ...
web/                # React frontend (Vite)
├── src/
│   ├── App.tsx
│   ├── components/ # 8 tab pages
│   └── ...
└── dist/           # Built frontend (served by FastAPI)
```

## License

MIT — See [LICENSE](LICENSE) for details.

### Third-Party Licenses

**PyMuPDF (fitz)**: This software uses PyMuPDF (AGPL-3.0 licensed) for PDF operations including page count detection, text extraction, border cropping, and blank page removal. If you modify and distribute PyMuPDF-covered code, your work must be licensed under AGPL-3.0. For commercial use without AGPL obligations, obtain a separate license from Artifex Software.

Other dependencies are used under their respective open-source licenses (MIT, Apache 2.0, BSD).


## Format Support Notes

### Native Support
PDF, DOCX files are processed directly with high fidelity.

### Requires Conversion
The following Chinese academic formats require conversion before processing:

| Format | Source | Status | Recommendation |
|--------|--------|--------|----------------|
| `.caj` | CNKI (中国知网) | **caj2pdf CLI** (Tier 1), LibreOffice (Tier 2), stub fallback (Tier 3) | Install `caj2pdf` via GitHub for best results |
| `.nh` | CNKI rare format | No open-source parser available | **Export as PDF from CNKI** |
| `.kdh` | CNKI rare format | No open-source parser available | **Export as PDF from CNKI** |
| `.wd` | Wanfang (万方数据) | Proprietary binary | **Export as RIS/BibTeX from Wanfang website** |
| `.vip` | Weipu (维普/CQVIP) | Proprietary binary | **Export as RIS/BibTeX from CQVIP website** |

SmartLit provides export guides for all major literature management tools:
```bash
smartlit import guide zotero
smartlit import guide mendeley
smartlit import guide endnote
smartlit import guide noteexpress
```

For CAJ files, the recommended workflow is:
1. Open the file in CAJViewer
2. File → Print → Microsoft Print to PDF
3. Place the PDF in your scan directory

