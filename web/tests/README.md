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
python web/tests/actual_workflow.py --rag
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

The local acceptance does not treat drag-and-drop upload, in-page pause/resume/
stop, changing an existing record's category, or manually writing its note
again as supported. Those controls were unconnected or called a backend
operation that does not implement the action. The UI now states the limits;
normal pipeline classification and writing the note during import are separate.
