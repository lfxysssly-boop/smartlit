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

## Optional local language model

SmartLit supports an OpenAI-compatible model server on the same machine.
For example, with a **locally downloaded** GGUF from a trusted publisher,
run llama.cpp in another terminal:

```bash
llama-server -m ./qwen2.5-0.5b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 9931 -c 8192 -a qwen2.5-local --no-webui
```

Configure the API process with `SMARTLIT_AI_MODEL=openai/qwen2.5-local`,
`SMARTLIT_AI_API_BASE=http://127.0.0.1:9931/v1`, and
`SMARTLIT_CLASSIFIER_USE_LLM=false` to use rules for classification.
For CLI configuration use:

```yaml
ai:
  model: openai/qwen2.5-local
  api_base: http://127.0.0.1:9931/v1
classifier:
  use_llm: false
```

The loopback connection needs no cloud account, does not use a system proxy,
and does not fall back to cloud models. If you configure authentication on the
local server, set a separate environment variable for its token and point
`ai.api_key_env` at that variable. Don't reuse a cloud token for a local service.
For structured extraction the server must support OpenAI-compatible JSON schema
responses. Model weights are not part of the SmartLit installation. For a disconnected session, also
set `LITELLM_LOCAL_MODEL_COST_MAP=True` before launching SmartLit.

The model can make mistakes even when it returns valid JSON. SmartLit discards
unsupported extracted DOI and citation numbers. Given sufficient index evidence,
RAG can link a unique verbatim response to its exact fragment. Drafts with
missing/invalid references or no matching source quotes are not displayed;
SmartLit returns the original excerpts instead. A model-reviewed draft with
matching quotations is still not independently fact-checked. Synthesis uses selected excerpts, not
the full literature. Check the draft against the shown excerpts and original
PDFs. A valid citation number only proves that the source was supplied.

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

For a smoke test against a running loopback model, set
`SMARTLIT_TEST_LOCAL_MODEL_URL=http://127.0.0.1:9931/v1` and
`SMARTLIT_TEST_LOCAL_MODEL_NAME=openai/qwen2.5-local` and run
`python -m pytest -q --allow-hosts=127.0.0.1,::1 tests/test_real_local_model.py`.
This opt-in test generates its own PDFs. It does not use your library.
