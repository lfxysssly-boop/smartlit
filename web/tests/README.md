# SmartLit browser acceptance

Build the UI first, then install the Playwright test driver and a Chromium binary:

```sh
npm --prefix web ci
npm --prefix web run build
python -m pip install playwright
python -m playwright install chromium
```

Run the real browser-to-backend check from the repository root:

```sh
python -m pip install .
python web/tests/actual_workflow.py --rag --controls --record-actions --synthesis
```

This starts its own loopback-only SmartLit server and temporary SQLite database
and vault. It uses synthetic PDFs and replaces AI extraction with a deterministic
test double. Document parsing, API routes, database writes, note writes, and
downloads are real. No application/provider credentials are passed to the
server. Use `--backend-repo` and `--backend-python` to test an independent
checkout or Python environment; omit `--rag` if testing the main library
workflow before the local retrieval changes. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE`
to an installed Chromium executable if the Playwright browser is unavailable.

For browser tests against a simulated API contract, start the built frontend
with `npm --prefix web run preview -- --host 127.0.0.1`, then run
`python web/tests/local_workflow.py` in another shell.

The import UI accepts local paths rather than browser uploads. The controls check
pauses and stops at document boundaries, resumes without losing pending records,
and verifies notes are written. The record-actions check saves a manual category
and confirms that syncing it only updates the existing note's category (the
body is preserved and no model/provider is called). Cancelling and repeating the
action leave the original note unchanged.


The synthesis check uses the real evidence-only result with no model configured.
It verifies that selected documents have page-tagged evidence and that the
Markdown download contains it. The simulated contract separately verifies the
UI labels for generated answers without invoking a provider.
The classification check also verifies that a batch move requires explicit
source and target categories, previews without writing, and reports each result.
The simulated contract adds a second page and a partial failure case.
