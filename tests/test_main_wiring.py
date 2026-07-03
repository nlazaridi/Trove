import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    import database
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    database.init_db()

    import ai_helper
    async def fake_embed(text):
        return []
    monkeypatch.setattr(ai_helper, "embed_text", fake_embed)

    import main
    return TestClient(main.app)


def test_create_item_invokes_vault_sync(client, monkeypatch):
    import vault_sync
    captured = {}

    async def fake_sync(item):
        captured["url"] = item.get("url")
        return vault_sync.SyncResult(vault_sync.SyncStatus.WROTE)

    monkeypatch.setattr(vault_sync, "sync_source_to_vault", fake_sync)

    resp = client.post(
        "/items",
        json={"url": "https://youtu.be/abc123XYZ00", "title": "T", "item_type": "video"},
    )
    assert resp.status_code == 200
    # TestClient runs BackgroundTasks after the response
    assert captured.get("url") == "https://youtu.be/abc123XYZ00"


def test_create_item_survives_vault_sync_error(client, monkeypatch):
    import vault_sync

    async def boom(item):
        raise RuntimeError("sync exploded")

    monkeypatch.setattr(vault_sync, "sync_source_to_vault", boom)

    resp = client.post("/items", json={"url": "https://x.com/a", "title": "T"})
    assert resp.status_code == 200  # save unaffected by sync failure
