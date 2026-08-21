# Notes

Lightweight capture that should eventually promote into platform/domain HTML pages.

Notes are the **source of truth** for meetings; `meetings/*.html` is generated from them.
Edit the markdown, never the generated page.

## Layout

```
Notes/
  YYYY/
    YYYY-MM-DD-topic.md               meeting note (YAML front matter + fixed sections)
  transcripts/
    YYYY/
      YYYY-MM-DD-topic.txt            speaker-labelled transcript
  adrs/
    ADR-0001-title.md
```

## Habit

1. Capture — record with a local notetaker, or use `templates/MEETING-NOTES.md` by hand.
2. Ingest — `python tools/ingest_meeting.py <export> --domain <slug> --llm`.
3. Publish — `python tools/render_meetings.py && python tools/build_search_index.py --keyword-only`.
4. Promote durable decisions to an ADR, and settled positions onto the site
   (`prompts/14-corpus-to-docs.md` writes from the whole corpus, not one meeting).

See [`MEETING-PIPELINE.md`](../MEETING-PIPELINE.md) for the tooling and the off-the-shelf options.

## Front matter contract

`tools/render_meetings.py` and `tools/corpus_context.py` read these keys:

| Key | Notes |
|---|---|
| `type` | must be `meeting` for the note to be picked up |
| `date` | `YYYY-MM-DD`, required |
| `title`, `slug`, `domain` | domain is a domain slug, or empty |
| `attendees`, `tags`, `systems` | inline YAML lists |
| `source` | which recorder produced the transcript |
| `transcript` | path relative to the note |
| `decisions_count`, `actions_count` | shown in the meetings table |
| `promoted` | flip to `true` once the note has been written into the site |

The vault is plain markdown with standard YAML, so pointing Obsidian, Logseq or Khoj at
`Notes/` works without converting anything.

Do not store credentials, production data, or employer-confidential schemas in a personal portable copy.
