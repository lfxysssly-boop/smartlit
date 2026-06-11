# SmartLit

Academic Literature Intelligent Processing System

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10--3.13-blue)](https://www.python.org)
[![Tests](https://img.shields.io/badge/tests-1340%20passed-green)]()
[![Version](https://img.shields.io/badge/version-0.0.1-blue)]()
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)]()

SmartLit automates the full lifecycle of academic literature: scanning, deduplication, format conversion, quality validation, PDF cleaning, language/OCR detection, parsing, AI extraction, quality assessment, classification, Obsidian export, and multi-target sync.

---

## Features

- **9-Stage Automated Pipeline**: scan+dedup > convert > validate > clean > detect > parse > extract > assess > classify > save+sync
- **4-Layer Self-RAG**: retrieval decision, relevance verification, fact verification, and usefulness check — with source page citations
- **Knowledge Synthesis**: 4 types of academic synthesis (research status, methodology comparison, literature review, gap analysis) with citation verification
- **Multi-format Support**: PDF, DOCX, LaTeX, Markdown, HTML, plus Chinese academic formats (CAJ, NH, KDH, WD, VIP)
- **Obsidian Integration**: Auto-generate structured notes with Dataview-compatible frontmatter, wiki links, and knowledge graph
- **Vector Search**: ChromaDB-backed semantic search with production-grade optimization (<50ms query at 100k vectors)
- **CAJ Native Parser**: Direct CAJ v7.x parsing with 95%+ success rate; v6.x and encrypted files fall back gracefully
- **Memory Pool**: GC-triggered memory management for batch processing (<500MB peak at 100 papers)
- **Real-time Progress**: WebSocket pipeline monitoring with pause/resume/stop controls
- **Web UI**: React 19 + TypeScript + TailwindCSS dashboard with 8 tab pages
- **Multi-Target Sync**: Notion, Feishu (Lark) Bitable, webhook notifications with HMAC-SHA256 signing
- **Model Fallback Chain**: Automatic fallback across multiple LLM models with per-model retries

## Honest Scope

SmartLit aims to be practical, not perfect. Here's what you should know:

- **CAJ format**: ~95% success rate for v7.x files; v6.x files and password-encrypted CAJs fall back to manual PDF conversion guidance
- **RAG answers**: Always cite sources with page numbers, but verify important claims against the original paper
- **Large files**: Processing PDFs >100 pages or batches >50 files may use significant memory (>500MB); use batch processing for large workloads
- **OCR**: Not enabled by default; enable `mineru.enable_ocr: true` in config for scanned documents
- **Watermarks**: Basic watermark level suppression works for standard academic watermark patterns; complex watermarks may not be fully removed

## Quick Start

### Prerequisites

- Python 3.10 - 3.13 (recommended: 3.11; Python 3.12-3.13 usable but not fully tested; Python 3.14 not yet supported)
- Node.js 18+
- Git

### Installation

```bash
# Clone the repository
git clone https://github.com/lfxysssly-boop/smartlit.git
cd smartlit

# Install Python dependencies
pip install -e .

# Install frontend dependencies and build
cd web
npm install
npm run build
cd ..
```

### Running

```bash
# Start the server
smartlit run

# Open the web UI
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

API keys are read from environment variables — see `config.default.yaml` for the full list.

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
smartlit/              # Python backend (FastAPI, 30+ modules)
├── pipeline.py        # Core 9-stage pipeline orchestrator
├── api.py             # HTTP API (37+ endpoints)
├── rag_engine.py      # 4-layer Self-RAG with anti-hallucination
├── synthesis_engine.py     # Knowledge synthesis generator
├── ai_engine.py       # AI extraction engine (LiteLLM + Instructor)
├── vector_store.py    # ChromaDB integration with production tuning
├── config.py          # Pydantic v2 configuration system
├── db.py              # SQLite state database
├── classifier.py      # LLM/rule/ensemble classification
├── pdf_cleaner.py     # PDF cleaning pipeline
├── format_converter.py     # Multi-format conversion (CAJ, DOCX, etc.)
├── markdown_converter.py   # MinerU cloud/local parsing backend
├── obsidian_output.py      # Obsidian note generator
├── memory_pool.py     # Memory management for batch processing
├── cli.py             # Typer command-line interface
├── sync/              # Notion, Feishu, webhook sync targets
├── parsers/           # CAJ native parser
└── utils/             # Hashing, logging, validation utilities

web/                   # React frontend (Vite + TypeScript)
├── src/
│   ├── App.tsx
│   ├── components/    # 8 tab pages
│   └── ...
└── dist/              # Built frontend (served by FastAPI)
```

## Known Limitations

- **Python 3.14**: Not yet supported due to dependency compatibility (Pydantic, ChromaDB)
- **Python 3.12-3.13**: Functionally usable but not fully tested in CI
- **test_markdown_converter.py**: Has a known hang issue under certain conditions; skipped in CI
- **CAJ/NH/KDH formats**: No open-source parser available for NH/KDH; CAJ v6.x and encrypted files require manual PDF conversion
- **Watermark removal**: Basic academic watermark patterns are handled; complex watermarks may not be fully removed
- **RAG latency**: First query may be slow (~5-10s) while ChromaDB loads the vector index
- **SQLite**: Transaction limits may apply under very high concurrent writes (>100 simultaneous connections)
- **Windows paths**: All paths in configuration use forward slashes or escaped backslashes

## Format Support Notes

### Native Support

PDF, DOCX files are processed directly with high fidelity.

### Requires Conversion

The following Chinese academic formats require conversion before processing:

| Format | Source | Status | Recommendation |
|--------|--------|--------|----------------|
| `.caj` | CNKI (China National Knowledge Infrastructure) | **caj2pdf CLI** (Tier 1), LibreOffice (Tier 2), stub fallback (Tier 3) | Install `caj2pdf` via GitHub for best results |
| `.nh` | CNKI rare format | No open-source parser available | **Export as PDF from CNKI** |
| `.kdh` | CNKI rare format | No open-source parser available | **Export as PDF from CNKI** |
| `.wd` | Wanfang Data | Proprietary binary | **Export as RIS/BibTeX from Wanfang website** |
| `.vip` | CQVIP | Proprietary binary | **Export as RIS/BibTeX from CQVIP website** |

SmartLit provides export guides for all major literature management tools:

```bash
smartlit import guide zotero
smartlit import guide mendeley
smartlit import guide endnote
smartlit import guide noteexpress
```

For CAJ files, the recommended fallback workflow is:

1. Open the file in CAJViewer
2. File > Print > Microsoft Print to PDF
3. Place the PDF in your scan directory

## License

MIT — See [LICENSE](LICENSE) for details.

### Third-Party Licenses

**PyMuPDF (fitz)**: This software uses PyMuPDF (AGPL-3.0 licensed) for PDF operations including page count detection, text extraction, border cropping, and blank page removal. If you modify and distribute PyMuPDF-covered code, your work must be licensed under AGPL-3.0. For commercial use without AGPL obligations, obtain a separate license from Artifex Software.

Other dependencies are used under their respective open-source licenses (MIT, Apache 2.0, BSD).
