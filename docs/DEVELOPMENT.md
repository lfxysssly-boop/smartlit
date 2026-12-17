# SmartLit development

Use a virtual environment with Python 3.11 or 3.12. The following commands run
from the repository root. On Windows use the matching Python launcher or
activate the virtual environment first.

```bash
python -m pip install -e ".[dev]"
python -m uvicorn smartlit.api:create_app --factory --host 127.0.0.1 --port 2659 --reload
```

Hot reload requires the explicit `--reload` flag. OpenAPI is at `/docs`.
See [local setup](deployment.md) for the difference between CLI and server
configuration, the limits of optional API tokens and provider data handling.

## Frontend

In a separate terminal, run `npm ci` in `web/` with Node.js 22.12+.
Run `npm run dev` for Vite with the existing `/api` and `/ws` proxies.
For the integrated UI, run `npm run lint` then `npm run build` and restart
the API from the repository root so it can find `web/dist`.

## Verification

Use a disposable checkout without real data or API keys. For the default
parser, API aliases and packaged resources:

```bash
python -m pytest -q --timeout=30 tests/test_local_parsing.py tests/test_api_route_contract.py tests/test_package_resources.py tests/test_markdown_converter.py
```

CI installs `python -m pip install ".[dev]"` **without** editable mode.
It tests the installed wheel using `python -I -m pytest --import-mode=importlib`
and network restrictions. The synthetic PDF test uses the real local parser
and note writer with simulated AI output. CAJ tests use generated headers,
not real CAJ conversion. For platform flags and the exact subset see
[the workflow](../.github/workflows/ci.yml).

The broader suite (`python -m pytest tests/ --timeout=30`) also includes
integrations that may need extra resources such as an embedding model.
Its results are distinct from the CI subset.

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
└── pyproject.toml             # Dependencies and packaging
```

## Functional acceptance

`tests/test_product_workflow.py` generates its own text PDFs. It uses the
normal HTTP contracts, parser, database, note writer, index and export, and
substitutes only the structured language-model response. It checks that
reprocessing does not take sibling files, that identical basenames in different
directories do not overwrite evidence, and that the original page numbers are
preserved even when PDF cleaning removes blank pages.

The optional canonical CAJ case generates its own CAJ container in a temporary
directory. Point `SMARTLIT_TEST_CAJ2PDF` at a reviewed local executable of
the original `caj2pdf` CLI (`caj2pdf convert input -o output`); use an absolute
path. The test verifies the distinct text on both converted pages and the
generated note. It is skipped on machines without that explicit setup.
It does not establish compatibility with historical, scanned or protected variants.

For Linux, in a fresh virtual environment with `.[dev]` installed:

```bash
python -m pytest -q --disable-socket --allow-unix-socket --timeout=30 \
  tests/test_product_workflow.py tests/test_retrieval_evidence.py
```
