# Using this notebook as an Obsidian vault

`Notes/` is plain markdown with standard YAML front matter, so Obsidian can open it directly.
Nothing is converted and nothing is locked in — the same files stay readable by `grep`, by the
scripts in `tools/`, and by any other editor.

```powershell
python tools/setup.py --obsidian
```

Then in Obsidian: **Open folder as vault** → select `Notes/`.

Why `Notes/` and not the repo root: the vault stays the corpus, while generated HTML
(`archive/`), site assets and tooling stay out of your graph view and out of search results.

## What you get for free

The front matter this pipeline writes (`type`, `date`, `domain`, `tags`, `attendees`,
`systems`, `promoted`) is ordinary YAML, so Dataview and Bases queries work with no changes:

````markdown
```dataview
TABLE date, domain, tags FROM "" WHERE type = "meeting" AND promoted = false SORT date DESC
```
````

That query is your "meetings I have not written up yet" list.

## Plugins worth adding

Community plugins install from inside Obsidian (Settings → Community plugins) — they cannot be
scaffolded from a script, so this is a checklist rather than an install step.

| Plugin | Why |
|---|---|
| [Dataview](https://github.com/blacksmithgu/obsidian-dataview) | Query the front matter above |
| [Templater](https://github.com/SilentVoid13/Templater) | Note templates with dates and prompts |
| [Smart Connections](https://github.com/brianpetro/obsidian-smart-connections) | Local embeddings, "related notes" as you write |
| [Copilot](https://github.com/logancyang/obsidian-copilot) | Chat over the vault with a local Ollama model |

Licensing note if that matters to you: Obsidian itself is closed source (free for work since
Feb 2025), Copilot is AGPL-3.0 with a paid tier, and Smart Connections is source-available
rather than OSI-open.

## Connecting email

Obsidian has no built-in mail support, but this is well-trodden ground. Three approaches, in
increasing order of control:

**1. An import plugin — easiest.**

| Plugin | Notes |
|---|---|
| [E-mail Importer (IMAP)](https://github.com/andreas13xxx/obsidian-mail-importer) | Pulls unread IMAP mail into the vault as markdown with front matter and attachments |
| [Email-to-Vault](https://github.com/mnaoumov/obsidian-email-to-vault) | Your own IMAP server, or a one-click disposable mailbox; IMAP mode is desktop-only |
| [Gmail Mailbox](https://community.obsidian.md/plugins/gmail-mailbox) | One note per Gmail message plus a per-label thread index; also mirrors Google Calendar |
| [obsidian-google-mail](https://github.com/anicholson/obsidian-google-mail) | Gmail → markdown via the Google API |

⚠️ Several of these store the IMAP password **in plaintext** in the plugin's settings file.
Use a provider app-password, never your real one, and never commit `.obsidian/plugins/*/data.json`.

**2. Forward-to-file.** Set up a mail rule that forwards anything worth keeping to a dedicated
address, then let one of the plugins above watch only that mailbox. Far less noise than syncing
a whole inbox, and it makes "keep this" an explicit decision rather than a default.

**3. Ingest it like any other document — no plugin.** Export or save the messages you care
about (`.eml`, `.txt`, `.pdf`, or a printed thread) into `inbox/`, then:

```powershell
python tools/ingest_document.py --dir inbox --recursive --llm
```

They land in the same corpus as your meetings and documents, so `corpus_context.py` and
`doc_freshness.py` see them. This is the option that keeps email inside the *documentation*
loop rather than just the *notes* loop — a decision made over email counts the same as one made
in a meeting.

If you want mail pulled in automatically rather than by hand, say so and I will add
`tools/ingest_email.py` (IMAP → `Notes/documents/`, credentials from environment variables,
same shape as the other ingesters).

## Keeping Obsidian and git happy together

Add these to `.gitignore` if you enable plugins with local state:

```
Notes/.obsidian/workspace.json
Notes/.obsidian/plugins/*/data.json
```

The first is per-machine window layout; the second is where plugins keep credentials.

## Mobile

Obsidian's mobile app opens the same vault through iCloud/Dropbox/Syncthing or Obsidian Sync.
The Python tooling is desktop-only, which is the right split: capture anywhere, run the
pipeline when you are back at a machine.
