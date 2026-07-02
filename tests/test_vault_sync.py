import importlib
from pathlib import Path

import vault_sync


def test_resolve_vault_path_uses_env_when_dir_exists(tmp_path, monkeypatch):
    monkeypatch.setenv("SECOND_BRAIN_PATH", str(tmp_path))
    importlib.reload(vault_sync)
    assert vault_sync.resolve_vault_path() == tmp_path


def test_resolve_vault_path_none_when_missing(tmp_path, monkeypatch):
    missing = tmp_path / "does-not-exist"
    monkeypatch.setenv("SECOND_BRAIN_PATH", str(missing))
    importlib.reload(vault_sync)
    assert vault_sync.resolve_vault_path() is None


def test_sync_status_values():
    assert vault_sync.SyncStatus.WROTE.value == "wrote"
    assert vault_sync.SyncStatus.SKIPPED_EXISTS.value == "skipped_exists"


def _make_note(vault: Path, rel: str, sources: list[str]) -> None:
    note = vault / rel
    note.parent.mkdir(parents=True, exist_ok=True)
    src_lines = "\n".join(f'  - "{s}"' for s in sources)
    note.write_text(
        f"---\ntype: knowledge\norigin: compiled\nsources:\n{src_lines}\n"
        f"created: 2026-07-03\n---\n\n# Note\n",
        encoding="utf-8",
    )


def test_note_exists_true_for_flat_note(tmp_path):
    url = "https://youtu.be/abc123XYZ00"
    _make_note(tmp_path, "knowledge/2026-07-03-x.md", [url])
    assert vault_sync.note_exists_for_source(url, tmp_path) is True


def test_note_exists_true_for_nested_project_note(tmp_path):
    url = "https://example.com/article"
    _make_note(tmp_path, "knowledge/projects/trove/learnings/2026-07-03-y.md", [url])
    assert vault_sync.note_exists_for_source(url, tmp_path) is True


def test_note_exists_false_when_absent(tmp_path):
    _make_note(tmp_path, "knowledge/2026-07-03-x.md", ["https://other.com/z"])
    assert vault_sync.note_exists_for_source("https://youtu.be/abc123XYZ00", tmp_path) is False


def test_note_exists_false_when_no_knowledge_dir(tmp_path):
    assert vault_sync.note_exists_for_source("https://youtu.be/abc123XYZ00", tmp_path) is False


def test_note_exists_false_for_empty_url(tmp_path):
    _make_note(tmp_path, "knowledge/2026-07-03-x.md", ["https://youtu.be/abc123XYZ00"])
    assert vault_sync.note_exists_for_source("", tmp_path) is False


def test_note_exists_tolerates_malformed_frontmatter(tmp_path):
    note = tmp_path / "knowledge" / "bad.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("no frontmatter here, just text", encoding="utf-8")
    assert vault_sync.note_exists_for_source("https://youtu.be/abc123XYZ00", tmp_path) is False


def test_build_ingest_prompt_contains_url_and_instructions():
    item = {"url": "https://youtu.be/abc123XYZ00", "title": "Great Video", "item_type": "video"}
    prompt = vault_sync.build_ingest_prompt(item)
    assert "https://youtu.be/abc123XYZ00" in prompt
    assert "ingest" in prompt.lower()
    lower = prompt.lower()
    assert "do not ask" in lower or "without asking" in lower or "autonomous" in lower
    assert "already cites" in lower or "already exists" in lower
    assert "transcript" in lower
    assert "commit" in lower  # instructs NOT to commit
