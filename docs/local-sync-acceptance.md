# External sync: local acceptance and configuration

SmartLit does not send a record to an external service in the ingestion
pipeline. In the desktop Sync panel, choose one configured destination and one
completed record before sending. The desktop sends bibliographic metadata
only; it does not send original documents, extracted text or local paths.
A caller of the Python adapters can explicitly supply an abstract in addition
to that metadata.

| Target | What the connection check proves | What a sync does |
| --- | --- | --- |
| Notion | Read access to a configured database; not write permission | Find by `file_id`; create only after an empty query, otherwise update one matching page |
| Feishu | App credentials can obtain a tenant token; not the destination permissions | Search/create/update a Bitable record or write a separate, marked text block in Docs |
| Webhook | Accessible configuration only, unless a signed test ping was explicitly selected | Send a UTF-8 JSON event to each configured receiver, without following redirects |

Use your own trusted target only, and configure credentials locally. Neither
status nor per-receiver test output includes credential values or destination
URLs. No production service was used for these acceptance tests.

## Notion

Keep the integration token in `NOTION_API_TOKEN`. Share a single-data-source
database with that integration. This adapter pins the legacy
[2022-06-28 database API](https://developers.notion.com/reference/post-database-query);
it does not support databases with several data sources. Create a text
property named `file_id` (for deduplication); the default fields need
`Title` (title), `Authors` (text), `Year` (number), `DOI` (text),
`Category` (select) and optionally `Abstract` (text). A failed or ambiguous
lookup never causes a create.

## Feishu

Use the app credential environment variables `FEISHU_APP_ID` and
`FEISHU_APP_SECRET`. Give the app access to the destination and the necessary
Base or Docs permissions. Do not copy the tenant token to configuration.

- Bitable: set both `bitable_app_token` and `bitable_table_id` and create
  the columns named in `bitable_field_map`. For `overwrite`, map `file_id`
  to a dedicated text column; matching by title alone never overwrites rows.
  `skip` matches by that ID when configured, otherwise by exact title.
- Docs: with no `doc_token`, a new document is created and its text block
  is then written; success requires both. With `doc_token`, `skip` leaves an
  existing matching SmartLit block intact and otherwise adds a block;
  `overwrite` patches only the one block bearing that exact record marker,
  leaving unrelated content untouched. `create_new` deliberately creates
  a new document. If the second step of document creation fails, the provider
  may retain a blank document; check the destination before retrying.
- Official contracts: [Docs and blocks](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/docx-overview)
  and [Bitable records](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/update).

## Webhooks

Use HTTPS for non-loopback deployment and a signing secret. For both a test
ping and notification, `X-SmartLit-Signature` is `sha256=` followed by the
hex HMAC-SHA256 of the exact UTF-8 request body. Events are intentionally not
exactly-once: bounded retries of transient errors may redeliver an event.
A non-2xx response is not delivery confirmation; a partial delivery is
reported as unsuccessful. Real receiver/proxy behavior and vendor permissions
must be checked separately from the offline contract test.

## Verification without credentials

```sh
python -m pytest -q --disable-socket --allow-unix-socket tests/test_sync_contracts.py tests/test_sync.py tests/test_feishu_sync.py tests/test_feishu_e2e.py
```

The provider fixtures inspect real prepared HTTP requests (method, payload,
header, URL and timeout) and simulate responses. The tests do not contact
Notion, Feishu, or an external webhook.
