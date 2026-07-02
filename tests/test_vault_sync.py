import importlib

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
