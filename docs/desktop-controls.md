# Desktop processing and note maintenance

Use one local SmartLit service per working directory. A running import may
take time to index or write its current document. **Pause** and **Stop**
take effect before the next document, not during a document write or provider
call. The intermediate states are `pausing` and `stopping`. **Resume**
continues the same paused job (or cancels a pending pause). After a job stops,
unstarted documents from the import remain pending. **Continue pending** runs
those records in the current database. Moving or editing the source documents
in the meantime can cause the next parse to fail.

A completed record can have a user-entered **Category**. Saving the category
updates SQLite and attempts to refresh the local retrieval index. It does not
change the note or call a model. If the local index cannot be refreshed, the
response states that the edit was saved but indexing was not updated; rebuild
when the index is available.

**Update existing note** applies that category to the linked Markdown note in
the configured Obsidian output folder. It does not regenerate the note, touch
the source document, call a model, or send anything to a sync target. The
original body, citations, hand edits, and unrelated YAML fields are retained.
The note needs a valid YAML header. A missing or moved note is not recreated
and does not count as a success.

These actions are also available through the local API:
- `GET /api/pipeline/status`; `POST /api/pipeline/pause`,
  `/api/pipeline/resume`, or `/api/pipeline/stop`.
- `POST /api/records/{id}/classify` with a JSON `category` string.
- `POST /api/records/{id}/sync` to update the linked local note only.
