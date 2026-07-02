import asyncio
import os
import uuid
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

UPLOADS_DIR = Path("uploads")
UPLOADS_DIR.mkdir(exist_ok=True)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import database
import metadata_fetcher
import ai_helper
import vault_sync

app = FastAPI(title="Trove")


# ── Models ──────────────────────────────────────────────────────────────────

class FetchRequest(BaseModel):
    url: str


class ItemCreate(BaseModel):
    url: str = ""
    title: str = ""
    thumbnail: str = ""
    summary: str = ""
    themes: List[str] = []
    notes: str = ""
    reminder_date: Optional[str] = None
    item_type: str = "video"
    file_path: str = ""
    view_count: Optional[int] = None
    upload_date: Optional[str] = None


class ItemUpdate(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    themes: Optional[List[str]] = None
    status: Optional[str] = None
    notes: Optional[str] = None
    reminder_date: Optional[str] = None
    item_type: Optional[str] = None
    file_path: Optional[str] = None


# ── Startup ──────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    database.init_db()
    UPLOADS_DIR.mkdir(exist_ok=True)
    asyncio.create_task(_reindex_missing())


async def _reindex_missing():
    """Background task: generate embeddings for items added before semantic search."""
    await asyncio.sleep(2)
    missing = database.get_items_without_embeddings()
    if not missing:
        return
    print(f"[reindex] Generating embeddings for {len(missing)} item(s)…")
    for v in missing:
        text = f"{v['title']}\n{v['summary']}\n{v['notes']}".strip()
        if text:
            emb = await ai_helper.embed_text(text)
            if emb:
                database.update_item_embedding(v["id"], emb)
        await asyncio.sleep(0.4)
    print("[reindex] Done.")


async def _embed_and_store(item_id: int, title: str, summary: str, notes: str):
    """Generate and persist an embedding for a single item."""
    text = f"{title}\n{summary}\n{notes}".strip()
    if not text:
        return
    emb = await ai_helper.embed_text(text)
    if emb:
        database.update_item_embedding(item_id, emb)


async def _sync_to_vault(item: dict):
    """Best-effort: mirror a newly-added source into the second-brain vault."""
    try:
        result = await vault_sync.sync_source_to_vault(item)
        print(f"[vault_sync] {result.status.value}"
              + (f": {result.detail}" if result.detail else ""))
    except Exception as e:  # never let a background failure surface
        print(f"[vault_sync] unexpected error: {e}")


# ── Routes ───────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root():
    with open("static/index.html", encoding="utf-8") as f:
        return f.read()


@app.get("/api/status")
async def api_status():
    result = await ai_helper.check_connection()
    return result


@app.post("/fetch")
async def fetch_item(req: FetchRequest):
    """Fetch metadata + AI summary + suggested themes for a URL without saving to DB."""
    meta = await asyncio.to_thread(metadata_fetcher.fetch, req.url)
    summary, themes = await asyncio.gather(
        ai_helper.summarize(meta.get("title", ""), meta.get("description", "")),
        ai_helper.suggest_themes(meta.get("title", ""), meta.get("description", ""), meta.get("uploader", "")),
    )
    ai_error = ai_helper.get_last_error()
    return {**meta, "summary": summary, "themes": themes, "ai_error": ai_error}


@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """Accept a local file, store it in uploads/, extract text, return metadata."""
    suffix = Path(file.filename).suffix.lower()
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    dest = UPLOADS_DIR / stored_name

    content = await file.read()
    dest.write_bytes(content)

    item_type = _guess_item_type(suffix)
    title = Path(file.filename).stem.replace("_", " ").replace("-", " ")
    raw_text = await asyncio.to_thread(_extract_file_text, str(dest), suffix, title)

    summary, themes = await asyncio.gather(
        ai_helper.summarize(title, raw_text),
        ai_helper.suggest_themes(title, raw_text[:600], ""),
    )

    return {
        "title":     title,
        "thumbnail": f"/uploads/{stored_name}" if item_type == "image" else "",
        "summary":   summary,
        "themes":    themes,
        "item_type": item_type,
        "file_path": f"uploads/{stored_name}",
        "ai_error":  ai_helper.get_last_error(),
    }


def _guess_item_type(suffix: str) -> str:
    if suffix in {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"}:
        return "video"
    if suffix in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg"}:
        return "image"
    if suffix == ".pdf":
        return "pdf"
    if suffix in {".txt", ".md", ".rst", ".csv"}:
        return "text"
    return "file"


def _extract_file_text(filepath: str, suffix: str, fallback_title: str) -> str:
    """Extract readable text from a file for AI summarisation."""
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(filepath)
            pages_text = [p.extract_text() or "" for p in reader.pages[:15]]
            return "\n".join(pages_text)[:5000]
        except Exception as e:
            print(f"[upload] PDF extraction failed: {e}")
    elif suffix in {".txt", ".md", ".rst", ".csv"}:
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as f:
                return f.read(5000)
        except Exception:
            pass
    return fallback_title


@app.post("/items")
async def create_item(item: ItemCreate, background_tasks: BackgroundTasks):
    v = database.create_item(
        url=item.url,
        title=item.title,
        thumbnail=item.thumbnail,
        summary=item.summary,
        themes=item.themes,
        notes=item.notes,
        reminder_date=item.reminder_date or None,
        item_type=item.item_type or "video",
        file_path=item.file_path or "",
        view_count=item.view_count,
        upload_date=item.upload_date,
    )
    background_tasks.add_task(
        _embed_and_store, v["id"], item.title, item.summary, item.notes
    )
    background_tasks.add_task(_sync_to_vault, v)
    return v


@app.get("/items")
async def list_items(
    theme: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    mode: Optional[str] = None,
    item_type: Optional[str] = None,
    sort: Optional[str] = None,
):
    if mode == "semantic" and search:
        query_emb = await ai_helper.embed_text(search)
        if query_emb:
            return database.semantic_search(query_emb, theme=theme, status=status, item_type=item_type)
    return database.get_items(theme=theme, status=status, search=search, item_type=item_type, sort=sort)


@app.put("/items/{item_id}")
async def update_item(item_id: int, update: ItemUpdate, background_tasks: BackgroundTasks):
    fields = update.model_dump(exclude_unset=True)
    if "reminder_date" in fields and fields["reminder_date"] == "":
        fields["reminder_date"] = None
    v = database.update_item(item_id, fields)
    if not v:
        raise HTTPException(status_code=404, detail="Item not found")
    if any(k in fields for k in ("title", "summary", "notes")):
        background_tasks.add_task(
            _embed_and_store, v["id"], v.get("title",""), v.get("summary",""), v.get("notes","")
        )
    return v


@app.delete("/items/{item_id}")
async def delete_item(item_id: int):
    database.delete_item(item_id)
    return {"ok": True}


@app.get("/themes")
async def list_themes():
    return database.get_all_themes()


# ── Static files (must be last) ───────────────────────────────────────────────

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
app.mount("/static",  StaticFiles(directory="static"),  name="static")
