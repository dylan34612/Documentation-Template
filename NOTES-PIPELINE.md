# Notes pipeline

How to get from *raw material* — meetings, documents, your own notes — to *documentation that
stays true*, without writing it all by hand.

## What this is aiming at

Roughly the shape of Microsoft's Work IQ + Copilot: one index across everything you have, and
work products that come out finished rather than as drafts. Worth being accurate about where
they differ, because if you already have M365 Copilot at work, some of this overlaps.

**What Microsoft actually ships:** Work IQ is the context layer that grounds agents in
Microsoft 365 data — mail, Teams, SharePoint, Dataverse, Power BI — and reached GA as an API in
June 2026, billed through consumption-based Copilot Credits. Copilot Cowork sits on top and
executes a task end to end, returning a completed deliverable. So "it only answers questions"
would be wrong: it produces work.

| | Work IQ / Copilot | This notebook |
|---|---|---|
| Corpus | Your tenant, crawled automatically, permission-aware | Anything you put in `Notes/` and `inbox/`, assembled deliberately |
| Meeting capture | Automatic, inside Teams | Any local notetaker, or a manual transcript |
| Reach | Only what lives in Microsoft 365 | Any file, any source, any employer |
| Produces deliverables | Yes (Cowork) | Yes |
| **Durable artifact** | A deliverable per request | **A versioned site that accumulates** |
| Staleness | Not its job | `doc_freshness.py` names pages the corpus has passed |
| Cost | Licence + Copilot Credits | Free; a local model if you want zero cloud |
| Leaves the building | Yes, by design | Only if you choose a hosted model |

The real distinction is not "answers vs writes" — it is **per-request output vs an artifact that
accumulates**. Copilot gives you a strong answer or deliverable each time you ask. This gives
you documentation in git that gets *corrected* as the corpus grows, and tells you which pages
have fallen behind. If you have Copilot at work, the sane split is to let it handle in-tenant
Q&A and let this own the documentation that has to outlive any one vendor or job.

## The three jobs (only one is unsolved)

| Job | Status | Who does it |
|---|---|---|
| **Capture + transcribe** — record the room/call, speech-to-text, speaker labels | **Solved.** Many good local tools | An off-the-shelf notetaker |
| **Archive + retrieve** — keep everything, search across all of it | **Mostly solved.** Any markdown vault + semantic search | `ingest_*` → `Notes/` → site search |
| **Synthesize** — write and *maintain* documentation from the whole corpus | **Not solved off the shelf** | `corpus_context.py` + `doc_freshness.py` + `prompts/14-corpus-to-docs.md` |

Every notetaker on the market summarizes **one meeting**. Documentation is written from
**many** — the tenth meeting about ingestion should update the ingestion page, not produce a
tenth summary nobody reads. That last row is the only part worth building yourself, and it is
small. Do not build a recorder.

## What goes in the corpus

Everything lands in `Notes/` in one shape, whatever it started as:

| Source | Tool | Lands as |
|---|---|---|
| Recorded meeting | `ingest_transcript.py` | `type: meeting` + transcript |
| Voice memo, lecture, interview | `ingest_transcript.py --type idea\|lecture\|interview` | typed note + transcript |
| PDF, Word, PowerPoint, Excel, HTML, text | `ingest_document.py` | `type: document` + extracted text |
| A folder of documents | `ingest_document.py --dir inbox --recursive` | one note each |
| Something you type | `new_note.py --type journal\|idea\|reading` | typed note |
| Email | export to `inbox/`, then `ingest_document.py` (see `OBSIDIAN.md`) | `type: document` |

One query then reaches all of it.

## Recommended stack

1. **Capture:** [Hyprnote / anarlog](https://github.com/fastrepl/hyprnote) (MIT, local, no
   meeting bot — it listens to device audio, so it works with Zoom, Teams, Meet or a room
   mic alike). [Meetily](https://github.com/Zackriya-Solutions/meetily) (MIT) is the
   equivalent pick if you want Windows-first packaging and a choice of Whisper or Parakeet.
   Both keep audio on the machine and can summarize through a local Ollama model.
2. **Ingest:** `python tools/ingest_meeting.py <export> --domain <slug> --llm` — normalizes
   whatever the recorder exported into one note shape under `Notes/`.
3. **Archive:** `python tools/render_meetings.py` → browsable `meetings/` pages, picked up by
   the existing Ctrl/⌘K site search on the next index build.
4. **Synthesize:** `python tools/corpus_context.py --query "<topic>"` → paste into the agent
   prompt in `prompts/14-corpus-to-docs.md`.
5. **Stay honest:** `python tools/doc_freshness.py` lists pages the corpus has moved past, and
   `--emit-prompts` writes a per-page refresh brief with the evidence attached. Run it weekly;
   it is the difference between documentation that decays and documentation that keeps up.

### If you would rather not self-host the capture

Bot-based services (Otter, Fireflies, Granola, Zoom's own AI companion) all export markdown or
text; steps 2–4 work identically on their exports. The trade is that meeting audio leaves the
building — check that against your employer's policy before pointing one at internal calls.
[Vexa](https://github.com/Vexa-ai/vexa) (Apache-2.0) is the self-hosted middle ground: it runs
the bot yourself, joining Meet/Teams/Zoom and streaming speaker-attributed transcripts over its
own API.

## Off-the-shelf alternatives, and where they stop

| Tool | License | What it gives you | Where it stops |
|---|---|---|---|
| [Hyprnote / anarlog](https://github.com/fastrepl/hyprnote) | MIT | Local capture, transcription, summary; SQLite + markdown export | Summarizes one meeting; no cross-meeting doc writing |
| [Meetily](https://github.com/Zackriya-Solutions/meetily) | MIT | Same, Whisper or Parakeet, Ollama summaries | Custom summary templates are a paid tier |
| [Vexa](https://github.com/Vexa-ai/vexa) | Apache-2.0 | Self-hosted meeting-bot API, real-time transcripts, MCP server | Transcription only — no notes, no docs |
| **Obsidian** + plugins | Proprietary, **free for work** since Feb 2025 | Vault of plain markdown, [Whisper](https://community.obsidian.md/plugins/whisper) / [voice-notes](https://github.com/iahmedani/obsidian-voice-notes) plugins to record and transcribe in-app, [Copilot](https://github.com/logancyang/obsidian-copilot) (AGPL-3.0, paid tier for the agent features) or [Smart Connections](https://github.com/brianpetro/obsidian-smart-connections) (source-available, not OSI-open) to chat with the vault | Chat *answers*; it does not maintain a document. Closed source |
| [Logseq](https://github.com/logseq/logseq) | AGPL-3.0 | The open-source Obsidian analogue | Thinner AI plugin ecosystem; DB-version migration is unsettled |
| [Khoj](https://github.com/khoj-ai/khoj) | AGPL-3.0 | Self-hosted RAG over a markdown/Obsidian folder, local models via Ollama | Retrieval and Q&A, not authored documentation |
| [Reor](https://github.com/reorproject/reor) | AGPL-3.0 | Local note app with automatic linking + RAG over your notes | Same: answers questions, does not write your architecture pages |

**The pattern:** every one of these ends at *chat with your notes*. None of them keep
`governance.html` correct. That is why the corpus tooling here writes into pages instead of a
chat window.

### On Obsidian specifically

Worth knowing before you commit either way:

- It is **closed source but free for commercial use** — the commercial-license requirement was
  dropped in February 2025, so using it for work no longer costs anything.
- Its vault is **plain markdown in a folder**, which means it is not an either/or with this
  notebook. Point Obsidian at `Notes/` and you get graph view, backlinks, mobile and the
  plugin ecosystem on top of exactly the files these tools read and write. The front matter
  this repo writes is standard YAML, so Dataview/Bases queries work over it unchanged.
- Use it if you want the browsing and mobile experience. Skip it if a closed-source
  dependency in the middle of your notes is a problem — Logseq or plain files lose little.

## Speech-to-text, if you assemble it yourself

| Engine | Why |
|---|---|
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | Widest platform support (CPU, Metal, CUDA, Vulkan); `--stream` for live |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Best Python ergonomics, built-in VAD |
| NVIDIA Parakeet TDT | Much faster on CPU, English-first; leads Whisper large-v3 on the open ASR leaderboard |
| [pyannote](https://github.com/pyannote/pyannote-audio) `community-1` | Best free speaker diarization; [NeMo](https://github.com/NVIDIA/NeMo) or SpeechBrain if you need ungated weights |

On Windows, capturing the *other* side of a call needs WASAPI loopback —
[PyAudioWPatch](https://github.com/s0d3s/PyAudioWPatch) is the usual answer, and it is what the
desktop notetakers wrap. This is the fiddly part, and the best reason to let an existing app
own capture.

## Commands

```powershell
# one-time, anywhere you clone this
python tools/setup.py --all                    # or: .\tools\setup.ps1 -All

# capture
python tools/ingest_transcript.py "C:\path\to\export.vtt" --domain orders --llm
python tools/ingest_document.py --dir inbox --recursive --llm
python tools/new_note.py "Title" --type journal --open

# publish
python tools/render_notes.py
python tools/build_search_index.py --keyword-only

# write documentation from history
python tools/corpus_context.py --query "cdc ingestion" --include-transcripts -o pack.md
python tools/corpus_context.py --decisions          # every decision ever recorded
python tools/doc_freshness.py --emit-prompts refresh/
```

`--llm` targets any OpenAI-compatible endpoint; it defaults to Ollama at
`http://localhost:11434/v1`. Override with `MEETING_LLM_BASE_URL`, `MEETING_LLM_MODEL` and
`MEETING_LLM_API_KEY`. Without `--llm` the note is still created with the transcript attached
and the sections left for you or an agent to fill.

## Ground rules

- **Consent first.** Recording colleagues is a policy question before it is a technical one.
  Say you are recording; some jurisdictions require all-party consent.
- **Audio stays out of git.** `.gitignore` excludes media; transcripts are text and are kept.
- The warning in `Notes/README.md` still applies: no credentials, production data or
  employer-confidential schemas in a portable personal copy.
- **Documents you index are copied as text into `Notes/documents/`.** That is what makes them
  searchable, and it is also how a confidential PDF quietly ends up in git. Check what you
  point `--dir` at.
