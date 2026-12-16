# Running SmartLit locally

Use a fresh virtual environment with Python 3.11 or 3.12. The UI requires a
source checkout and Node.js 22.12+. From the repository root:

```bash
python -m pip install .
cd web
npm ci
npm run lint
npm run build
cd ..
python -m uvicorn smartlit.api:create_app --factory --host 127.0.0.1 --port 2659
```

Open http://127.0.0.1:2659/ and check http://127.0.0.1:2659/api/health.
The server looks for `web/dist` in the working directory at startup; the
Python wheel includes the CLI, configuration template and prompts, not the UI.
Use `--reload` only when developing. Stop the process with Ctrl+C.

## Configuration and data flow

`create_app` uses code defaults and environment overrides, not the CLI's
YAML. `SMARTLIT_API_TOKEN` enables Bearer checks on routes that declare them;
the browser UI does not automatically supply the token. Keep the server on
loopback. This setup is not a public deployment guide.

For a CLI preview in a new working directory, create a config and point the
scanner at a directory containing only approved test files:

```bash
python -m smartlit init --output config.yaml
python -m smartlit run --config config.yaml --scan-dir ./papers --dry-run
```

Without `--dry-run`, parsing runs locally with MarkItDown by default.
Selecting a MinerU cloud backend or setting `MINERU_API_TOKEN` is insufficient
on its own. Only set the YAML boolean `mineru.allow_cloud_upload: true` after
reviewing the provider's handling of filenames and document contents. This
also applies to existing configurations. Fallback is local only.

AI extraction and classification can independently send text to model
providers. Enabled sync integrations may send metadata or notes. Review those settings and avoid real documents and
credentials for test runs. See [development checks](DEVELOPMENT.md).

## Import, inspect, and search

The desktop UI accepts file paths **on the computer running the backend**.
Single-file processing only touches that selected file; directory import looks
for supported documents under the chosen directory. A manual-conversion
notice is not treated as source text for a note. Check the processing counts
instead of assuming that an accepted request created a note.

Local parsing does not run the language model for you. Without a working
configured model, the parsed text is retained and the record shows an AI
extraction failure; SmartLit does not write an AI note. After configuring the
provider, `python -m smartlit run --config config.yaml --retry-failed` retries
failed records in that configured database, not only a single selected file.
Review model data handling before reprocessing real documents.

Notes retain the original source and list the physical pages of a PDF with
selectable text. For a converted CAJ, the note links to the converted PDF and
retains the original CAJ path. A note finding gets a direct page link only
when its evidence text matches exactly one physical page. If you move the
source files, update your local links. Some external PDF viewers do not honor
a page fragment in a file link.

`POST /api/rag/query` uses local evidence retrieval by default. Use
`{"question": "...", "scope": "all"}` to search all indexed literature,
or supply an existing category as `scope`. Evidence results show the
physical page when available; a total page count is not a citation.
A fresh index uses offline term matching without the local Chroma MiniLM
cache, or local embeddings when that cache is already installed. There is no
automatic model download. If switching modes, configure a new collection
and rebuild the index rather than mixing incompatible embeddings. Run
`POST /api/index/rebuild` to index completed records with available parse
artifacts. An explicit rebuild also removes stale index entries; it does not delete documents or notes. Old parses that lack page evidence are not assigned guessed pages.
Model-generated answers require explicitly setting `generate: true` and a
configured model provider. This can send retrieved text to that provider.

Document processing runs serially in one backend process. Older
`ai.max_concurrent` values are accepted for compatibility but capped at
one worker. Requests that start processing on the same service wait for
the current job. Do not point multiple server processes at the same
working directory. A limited CLI index rebuild only refreshes the
selected records unless you explicitly request `--reset`.
