# Changelog

## [4.0.0] - 2026-06-09

### Overview

SmartLit 4.0 is a major release covering the full academic literature processing lifecycle: from PDF ingestion through AI-powered knowledge extraction, RAG question-answering, synthesis generation, and multi-target synchronization.

### New Features

#### RAG Question-Answering Engine
- Three-layer anti-hallucination: retrieval from ChromaDB, LLM generation with source citations, post-generation citation verification
- Confidence scoring based on citation validity and coverage
- Chinese and English prompt support

#### Knowledge Synthesis Generator
- Four synthesis types: research status overview, methodology comparison, literature review, gap analysis
- Configurable length (short/standard/long) and language (zh/en)
- Citation verification against source literature

#### Web UI Dashboard
- React 19 + TypeScript + TailwindCSS frontend with 8 pages
- Literature processing with real-time WebSocket progress monitoring
- RAG assistant with source card display and history
- Synthesis generator with Markdown rendering
- Classification management, sync manager, system diagnostics, settings panel
- Mobile-responsive layout with sidebar navigation

#### Multi-Backend Document Conversion
- 5 conversion backends: MinerU Cloud Agent, MinerU Cloud v4, MinerU Local CLI, MinerU Local Python, Microsoft markitdown
- Automatic fallback chain on backend failure
- Office format auto-routing (DOCX/PPTX/XLSX to markitdown)
- Pre-checks for file size and page count limits

#### Unified Import Hub
- 4 import formats: RIS, BibTeX, EndNote XML, CSV
- 11 literature management tool export guides (Zotero, Mendeley, EndNote, NoteExpress, XiaoLvJing, Doc2x, Citavi, Paperpile, ReadCube, Wanfang, Weipu)
- Auto-discovery of installed software databases
- Format auto-detection by magic number and content heuristics

#### Zotero Direct Connector
- Auto-discovery of local Zotero SQLite database
- Direct metadata extraction without manual export
- BibTeX export from Zotero library
- Graceful fallback to manual export instructions

#### AI Classification System
- LLM-based, rule-based, ensemble, and fuzzy matching classification
- 14 discipline categories with research tag extraction
- Batch classification with progress callbacks
- Archive folder routing based on configurable rules

#### Obsidian Knowledge Graph
- Author pages, topic pages, journal pages, year pages
- Map of Content (MOC) index page
- Incremental graph updates (only regenerate changed pages)
- Dataview-compatible frontmatter metadata

#### Multi-Target Sync
- Notion database sync with field mapping and deduplication
- Feishu (Lark) Bitable and document sync with conflict resolution
- Webhook notifications with HMAC-SHA256 signing and retry logic
- SyncManager coordinating all targets with failure isolation

#### Pipeline Control
- Pause/resume/stop with thread-safe signal passing
- Concurrent processing via ThreadPoolExecutor
- Batch processing with configurable batch_size
- Graceful and immediate stop modes

#### Model Fallback Chain
- Multi-model configuration with per-model retries
- Timeout control per model
- Local fallback model support
- Unified LLM calling utility shared across engines

#### Prompt Management
- 16 discipline-specific YAML prompt templates
- 4 prompt sources: file, ai_generated, custom, hybrid
- 3 hybrid merge strategies: append, replace_empty, merge
- LLM-powered prompt generation and improvement
- Structural prompt optimizer (token savings without semantic change)

#### Quality Assessment
- Automated 0-100 scoring across 6 dimensions
- Citation cross-validation against source documents
- Low-quality flagging for human review
- Improvement suggestions per dimension

#### PDF Cleaning Pipeline
- Password removal with built-in dictionary (CNKI, Wanfang, Weipu common passwords)
- Rotation correction, watermark handling, border cropping
- Blank page removal with pixel-level analysis
- Metadata stripping for privacy protection

#### Structured Output
- Page layout models: TextBlock, TableBlock, ImageBlock, EquationBlock
- MinerU layout parser and Markdown table parser
- HTML table parsing with lxml or regex fallback

#### Configuration System
- YAML-based configuration with environment variable overrides
- Multi-environment profiles (config.{profile}.yaml overlay)
- Comprehensive validation with error/warning reporting
- Pydantic v2 models for all config sections

#### Error Handling
- Domain-specific exception hierarchy (SmartLitError base)
- Error report generation with traceback and context
- 12 error subtypes covering all subsystems

#### Export and Reporting
- BibTeX, RIS, CSV, JSON export formats
- Markdown processing report generation
- Per-file conversion reports with anomaly tracking
- Aggregate summary statistics

### Bug Fixes
- Fixed version inconsistency across pyproject.toml, api.py, and README
- Fixed CHANGELOG.md encoding corruption
- Fixed API route duplicate registration
- Fixed SQLite concurrent write issues with WAL mode
- Fixed config.default.yaml encoding for Chinese comments
- Added ChromaDB graceful degradation when not installed
- Added frontend Error Boundary for crash recovery
- Extended export formats with research_tags and quality_score fields

### Known Limitations
- Python 3.14 not yet supported due to dependency compatibility
- test_markdown_converter.py has a known hang issue (skipped in CI)
- CAJ/NH/KDH formats require manual PDF conversion (no open-source parser)
- SQLite has transaction limits under very high concurrent writes

### Dependencies
- Python >=3.10,<3.14
- Node.js 18+ (for frontend build)
- Key Python packages: fastapi, uvicorn, pydantic>=2.0, litellm, instructor, chromadb, pymupdf, apscheduler, typer, rich
