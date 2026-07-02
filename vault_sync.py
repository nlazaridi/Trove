"""Best-effort sync of a newly-added Trove source into the second-brain vault.

Spawns a Claude agent (Claude Agent SDK) that runs the existing `ingest` skill to
write a transcript-grounded, schema-valid knowledge note. Fully isolated from the
item save: any missing precondition or error is caught and logged, never raised.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

DEFAULT_VAULT: Path = Path.home() / "Desktop" / "AdviceRobo" / "second-brain"


class SyncStatus(str, Enum):
    WROTE = "wrote"
    SKIPPED_NO_VAULT = "skipped_no_vault"
    SKIPPED_NO_SDK = "skipped_no_sdk"
    SKIPPED_NO_URL = "skipped_no_url"
    SKIPPED_EXISTS = "skipped_exists"
    ERROR = "error"


@dataclass
class SyncResult:
    status: SyncStatus
    detail: str = ""


def resolve_vault_path() -> Path | None:
    """Vault dir from SECOND_BRAIN_PATH, else the default. None if it is not a dir."""
    raw = os.environ.get("SECOND_BRAIN_PATH", "").strip()
    path = Path(raw).expanduser() if raw else DEFAULT_VAULT
    return path if path.is_dir() else None


def _frontmatter_block(text: str) -> str:
    """Return the YAML frontmatter body (between the leading '---' and the next '---')."""
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[3:end] if end != -1 else ""


def note_exists_for_source(url: str, vault: Path) -> bool:
    """True if any knowledge note already cites `url` in its frontmatter."""
    if not url:
        return False
    knowledge = vault / "knowledge"
    if not knowledge.is_dir():
        return False
    for note in knowledge.rglob("*.md"):
        try:
            text = note.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if url in _frontmatter_block(text):
            return True
    return False
