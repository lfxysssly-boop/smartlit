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
providers. Indexing may download a model and enabled sync integrations may
send metadata or notes. Review those settings and avoid real documents and
credentials for test runs. See [development checks](DEVELOPMENT.md).
