# Notes

Lightweight capture that should eventually promote into platform/domain HTML pages.

Notes are the **source of truth** for everything in the corpus — meetings, documents and your
own writing. `archive/*.html` is generated from them; edit the markdown, never the page.

## Layout

```
Notes/
  YYYY/
    YYYY-MM-DD-topic.md               note (YAML front matter + fixed sections)
  transcripts/
    YYYY/
      YYYY-MM-DD-topic.txt            speaker-labelled transcript
  documents/
    {slug}.md                         indexed document
    text/{slug}.txt                   its extracted text
  adrs/
    ADR-0001-title.md
```

## Habit

1. Capture — record with a local notetaker, or use `templates/MEETING-NOTES.md` by hand.
2. Ingest — `ingest_transcript.py` for recordings, `ingest_document.py` for files,
   `new_note.py` for typed capture.
3. Publish — `python tools/render_notes.py && python tools/build_search_index.py --keyword-only`.
4. Promote durable decisions to an ADR, and settled positions onto the site
   (`prompts/14-corpus-to-docs.md` writes from the whole corpus, not one meeting).

See [`NOTES-PIPELINE.md`](../NOTES-PIPELINE.md) for the tooling and the off-the-shelf options,
and [`OBSIDIAN.md`](../OBSIDIAN.md) for using this folder as an Obsidian vault.

## Front matter contract

`tools/render_notes.py`, `tools/corpus_context.py` and `tools/doc_freshness.py` read these keys:

| Key | Notes |
|---|---|
| `type` | `meeting`, `call`, `interview`, `journal`, `idea`, `reading`, `lecture`, `document` |
| `date` | `YYYY-MM-DD`, required |
| `title`, `slug`, `domain` | domain is a domain slug, or empty |
| `attendees`, `tags`, `systems` | inline YAML lists |
| `source` | which recorder produced the transcript |
| `transcript` / `text_file` | body text, path relative to the note |
| `decisions_count`, `actions_count` | shown in the meetings table |
| `promoted` | flip to `true` once the note has been written into the site |

The vault is plain markdown with standard YAML, so pointing Obsidian, Logseq or Khoj at
`Notes/` works without converting anything.

Do not store credentials, production data, or employer-confidential schemas in a personal portable copy.
