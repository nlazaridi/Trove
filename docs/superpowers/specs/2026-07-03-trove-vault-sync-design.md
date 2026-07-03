# Design: Write new Trove sources into the second-brain vault

**Ticket:** nlazaridi/Trove#1
**Date:** 2026-07-03
**Status:** approved-pending-review

## Problem

Trove saves sources (YouTube, articles, GitHub, PDFs) locally with AI summaries and
tags, but adding a source does nothing to the second-brain vault
(`~/Desktop/AdviceRobo/second-brain`) — the machine-read knowledge layer the content
skills draw from. The two systems are disconnected. Most sources are YouTube videos,
whose real content lives in the transcript, not the title/metadata.

## Goal

When a new source is added to Trove, also write it into the vault's `knowledge/` as a
compiled knowledge note (valid frontmatter per VAULT-SCHEMA; body = What it is / Why it
matters / Key points / Sources). For video sources the note is grounded in the
transcript. `index.md` and `log.md` are updated. Re-adding the same source does not
duplicate the note.

## Chosen approach: Trove embeds a Claude agent that runs the `ingest` skill

Trove is a standalone Python/FastAPI app with no Claude agent in its process. Rather
than reimplement transcript→note compilation in plain Python, Trove will **embed a
Claude agent via the Claude Agent SDK** (operator decision) and drive the **existing
`ingest` skill** to do the work (no new skill — operator decision). This reuses the
already-shared pieces: `yt.py` for transcripts and the `ingest` skill for the vault
write-path (schema-valid note + `index.md` + `log.md`). It also lays SDK groundwork
Trove will reuse for future agentic features.

### Why not the alternatives
- **Plain-Python compilation** (Trove's `ai_helper` writes the note itself): rejected by
  operator in favour of embedding an agent for future reuse.
- **Drop a stub in `raw/` for later manual ingest**: fails "automatic + transcript-grounded on add".
- **A new standalone skill**: rejected — `ingest` already accepts a URL and pulls
  transcripts, so a new skill would duplicate it.

## Architecture

### Flow
```
POST /items (create_item)
  └─ save row to SQLite (unchanged)
  └─ background_tasks.add_task(_sync_to_vault, item)   # new, non-blocking
        └─ vault_sync.sync_source_to_vault(item)
             1. resolve vault path (SECOND_BRAIN_PATH env, else default)   -> skip if missing
             2. check preconditions (claude-agent-sdk importable)          -> skip if absent
             3. skip if source has no URL (uploaded local files are out of scope)
             4. idempotency: scan knowledge/**/*.md frontmatter `sources:` for this URL -> skip if found
             5. build the ingest prompt from the item
             6. run the Claude agent (query()) against the vault, enabling only the `ingest` skill
             7. log outcome (success / skipped / error). Never raise into the request path.
```

The vault write itself (note file, `index.md`, `log.md`, `[[links]]`, contradiction
flagging) is performed by the `ingest` skill running inside the agent — Trove does not
format frontmatter or touch `index.md`/`log.md` directly. VAULT-SCHEMA stays the single
contract.

### New module: `vault_sync.py`
Small, testable units with the SDK call isolated behind one function:

- `resolve_vault_path() -> Path | None` — `SECOND_BRAIN_PATH` env or default
  `~/Desktop/AdviceRobo/second-brain`; returns `None` if the dir does not exist.
- `note_exists_for_source(url: str, vault: Path) -> bool` — scans
  `knowledge/**/*.md`, parses YAML frontmatter, returns `True` if any note's `sources:`
  list contains `url`. This is the idempotency check (source URL is the stable key;
  re-adds create new DB rows but must not create new notes).
- `build_ingest_prompt(item: dict) -> str` — deterministic prompt instructing the agent
  to ingest the given URL **autonomously** (no confirmation questions), following the
  `ingest` skill, and to stop without writing if a note already cites the URL.
- `sync_source_to_vault(item: dict) -> SyncResult` — orchestrates steps 1–7 above.
  Returns a small result/enum (`WROTE | SKIPPED_* | ERROR`) for logging and tests.
- `_run_ingest_agent(prompt, vault)` — the only function that imports/calls the SDK
  `query()`; mocked in unit tests.

### SDK invocation (inside `_run_ingest_agent`)
```python
options = ClaudeAgentOptions(
    cwd=str(vault),                         # ingest's relative paths + VAULT-SCHEMA resolve here
    setting_sources=["user", "project"],    # discover ~/.claude/skills/ingest
    skills=["ingest"],                       # enable only ingest; auto-adds the Skill tool
    allowed_tools=["Read", "Write", "Edit", "Bash", "Skill", "Glob", "Grep"],
    permission_mode="bypassPermissions",     # non-interactive
    system_prompt={"type": "preset", "preset": "claude_code"},
    max_turns=40,                            # safety rail
)
# consume the query() async generator; capture the ResultMessage for logging
```
Bash is allowed because `ingest` shells out to `~/.claude/tools/youtube/yt.py transcript`.

### Integration point: `main.py`
Mirror the existing `_embed_and_store` background task. In `create_item`, after the
existing embed task, add `background_tasks.add_task(_sync_to_vault, v)` where
`_sync_to_vault` calls `vault_sync.sync_source_to_vault(...)` and logs the result. The
embedding flow is untouched.

### Configuration & auth
- **Auth:** the Agent SDK drives the local **Claude Code CLI** and inherits its auth. On
  Nikos's machine the CLI is logged in with his Claude subscription (same login as an
  interactive Claude Code session), so **no API key is required** for personal local use.
  `ANTHROPIC_API_KEY` is only an optional fallback for a machine without a logged-in CLI.
  (Anthropic's ToS steers *distributed third-party products* toward API-key billing; that
  does not apply to a personal local tool.)
- **Prerequisites:** the `claude-agent-sdk` package (added to `requirements.txt`) and a
  Claude Code CLI that is installed and authenticated. If either is missing, sync no-ops.
- `SECOND_BRAIN_PATH` — vault location (matches VAULT-SCHEMA + skills). Optional; default used.
- Add `SECOND_BRAIN_PATH` (and an optional, commented `ANTHROPIC_API_KEY`) to
  `.env.example`; note in README that vault sync is optional and needs the Claude Code
  CLI logged in + `claude-agent-sdk`.

### Error handling / graceful degradation
The vault sync is **best-effort and fully isolated from the save**. Any missing
precondition (no vault dir, SDK not importable, no URL) or any agent error at run time
(including auth failure when no logged-in CLI is present) is caught and logged; the item
is always saved and the HTTP response is unaffected. Because it runs in a
`BackgroundTask`, it never blocks the request.

## Scope decisions (flag for review)
- **URL-bearing sources only.** YouTube/article/GitHub/PDF-by-URL are synced (all handled
  by `ingest`, which fetches URL content / transcript). **Uploaded local files** (Trove
  `/upload`, no URL) are **out of scope** here — they'd need copying into the vault `raw/`
  first; deferred to a follow-up.
- **Skip on re-add** (no update/refresh of an existing note), keyed on source URL.
- **No git commit** by Trove — files are written; committing the vault is left to the
  operator/skills (matches how `ingest` and other skills already behave).
- The `ingest` skill's interactive steps ("discuss takeaways / confirm framing / ask if
  ambiguous") are **run autonomously** here: the prompt instructs the agent to make
  reasonable choices and not ask, since there is no human in the request loop.

## Testing (TDD)
No test suite exists today. Add `pytest` + `pytest-asyncio` (dev deps) and a `tests/`
dir. The SDK call is isolated so the rest is deterministically testable:
- `resolve_vault_path` — env set/unset, dir present/absent.
- `note_exists_for_source` — temp vault with/without a note citing the URL; nested
  `projects/` notes; malformed frontmatter tolerated.
- `build_ingest_prompt` — contains the URL and the autonomous/skip instructions.
- `sync_source_to_vault` — with `_run_ingest_agent` mocked: skips when no vault / SDK
  not importable / no URL / note already exists; calls the agent exactly once otherwise;
  swallows agent exceptions (incl. auth failure) and returns `ERROR` without raising.
- Manual smoke test (from ticket "How to verify"): add a real YouTube URL, confirm a
  transcript-based `knowledge/` note appears with citation, `index.md`/`log.md` updated,
  and re-adding it creates no duplicate. Then run the `lint` skill: no new orphan/
  frontmatter issues.

## Acceptance criteria mapping
- *Note with valid frontmatter on add* → `ingest` writes it per VAULT-SCHEMA.
- *YouTube grounded in transcript* → `ingest` pulls the transcript via `yt.py`.
- *index.md and log.md updated* → part of the `ingest` write-path.
- *Idempotent* → Python `note_exists_for_source` pre-check + prompt-level skip instruction.

## Out of scope
Uploaded local files without a URL; updating/refreshing existing notes; Trove-side git
commits of the vault; any change to Trove's embedding/semantic-search behaviour.
