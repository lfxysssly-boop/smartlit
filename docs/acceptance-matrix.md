# SmartLit acceptance matrix

The automated CI jobs exercise selected package contracts on Windows and Linux.
They are not an acceptance test for a configured account, real papers, or a hosted deployment.

| Workflow | What the local acceptance exercises | Boundaries |
| --- | --- | --- |
| Import, deduplicate, pause, resume, stop | Chromium against FastAPI and SQLite; a stop finishes the current document boundary and leaves pending work resumable | Not cancellation of an in-flight model call or a multi-process queue |
| Library and notes | Manual category persists; bulk changes require a preview and confirmation; note metadata update preserves edited content; BibTeX downloaded and parsed | Metadata-only changes do not rewrite notes unless requested |
| PDF / canonical CAJ / DOCX | Generated source fixtures run through local parsing and output; canonical CAJ needs installed caj2pdf; DOCX preserves text and tables | Does not qualify unknown/encrypted CAJ, NH or KDH variants; DOCX has no stable physical page number |
| Scanned PDF | Explicit local OCR with Tesseract; English scanned pages checked against original PDF page indexes | Install the needed language pack; English verification does not qualify Chinese or arbitrary layouts |
| Retrieval, generated answer and synthesis | Page-level local extraction and local search; optional loopback Qwen smoke verifies candidate generation and its evidence or an explicit evidence-only fallback | Do not treat evidence matching as independent verification of scientific claims |
| Scheduler and sync | Real local scheduler start, status and stop; one explicitly chosen target for sync; signed Webhook with a local receiver; simulated Notion and Feishu HTTP contracts | A connected account and proper permissions still need real-service acceptance; scheduler is local to the running process |

- Browser acceptance: [web/tests/README.md](../web/tests/README.md).
- Desktop controls: [desktop-controls.md](desktop-controls.md).
- Opt-in OCR: [local-ocr.md](local-ocr.md).
- Sync contract: [local-sync-acceptance.md](local-sync-acceptance.md).
- Local model settings: [deployment.md](deployment.md).
