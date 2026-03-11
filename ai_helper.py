import os
import json
import asyncio

from google import genai
from google.genai import types

# ── Clients (lazy-initialised) ────────────────────────────────────────────────
_gemini_client = None
_groq_client   = None
_last_error: str = ""

# ── Model names ───────────────────────────────────────────────────────────────
_GEMINI_MODEL = "gemini-2.5-flash-lite"
_EMBED_MODEL  = "gemini-embedding-001"    # Gemini-only; Groq has no embedding API
_GROQ_MODEL   = "llama-3.3-70b-versatile"


# ── Client helpers ────────────────────────────────────────────────────────────

def _get_gemini_client():
    global _gemini_client
    if _gemini_client is None:
        key = os.environ.get("GEMINI_API_KEY", "")
        if not key or key == "your_api_key_here" or key.strip('"\'') != key:
            return None
        _gemini_client = genai.Client(api_key=key)
    return _gemini_client



def _get_groq_client():
    global _groq_client
    if _groq_client is None:
        key = os.environ.get("GROQ_API_KEY", "")
        if not key or key == "your_groq_key_here":
            return None
        try:
            from groq import Groq
            _groq_client = Groq(api_key=key)
        except ImportError:
            return None
    return _groq_client


def _is_quota_error(e: Exception) -> bool:
    msg = str(e).lower()
    return any(kw in msg for kw in ("quota", "429", "resource_exhausted", "rate_limit", "rate limit"))


def get_last_error() -> str:
    return _last_error


# ── Groq sync helper ──────────────────────────────────────────────────────────

def _groq_complete(prompt: str, max_tokens: int) -> str:
    client = _get_groq_client()
    if not client:
        raise RuntimeError("GROQ_API_KEY not configured")
    resp = client.chat.completions.create(
        model=_GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content


# ── Public API ────────────────────────────────────────────────────────────────

async def check_connection() -> dict:
    """Try Gemini first, then Groq. Returns {ok, error, provider}."""
    global _last_error

    gem_key  = os.environ.get("GEMINI_API_KEY", "")
    groq_key = os.environ.get("GROQ_API_KEY", "")

    # ── Try Gemini ────────────────────────────────────────────────────────────
    if gem_key and gem_key != "your_api_key_here":
        def _ping():
            c = genai.Client(api_key=gem_key)
            c.models.generate_content(
                model=_GEMINI_MODEL,
                contents="hi",
                config=types.GenerateContentConfig(max_output_tokens=5),
            )
        try:
            await asyncio.to_thread(_ping)
            _last_error = ""
            return {"ok": True, "error": "", "provider": "Gemini"}
        except Exception as e:
            if not (_is_quota_error(e) and groq_key):
                _last_error = str(e)
                if not groq_key:
                    return {"ok": False, "error": str(e), "provider": "Gemini"}
            print(f"[ai_helper] Gemini unavailable ({e}), trying Groq…")

    # ── Try Groq ──────────────────────────────────────────────────────────────
    if groq_key:
        try:
            await asyncio.to_thread(_groq_complete, "hi", 5)
            _last_error = ""
            return {"ok": True, "error": "", "provider": "Groq"}
        except Exception as e:
            _last_error = str(e)
            return {"ok": False, "error": str(e), "provider": "Groq"}

    _last_error = "No AI API key configured (set GEMINI_API_KEY or GROQ_API_KEY)"
    return {"ok": False, "error": _last_error, "provider": "none"}


async def suggest_themes(title: str, description: str, uploader: str) -> list:
    base = [uploader] if uploader else []

    prompt = f"""You are helping someone organize their personal knowledge library.

Item title: {title}
Channel/Uploader: {uploader or "Unknown"}
Description: {description[:1500] if description else "Not provided"}

Generate relevant tags. Include:
1. The channel/uploader name exactly as given (always include if provided)
2. The main tool or software featured (e.g. "Claude Code", "Python", "n8n") — skip if none
3. The content type — pick ONE: tutorial, workflow, demo, review, interview, news, article, podcast, shorts, vlog, commentary
4. 1-2 broad topic tags (e.g. "AI", "automation", "productivity", "finance", "cooking")

Return ONLY a JSON array of short strings, no explanation. Example:
["Fireship", "Cursor", "tutorial", "coding"]

Rules: each tag max 3 words, total max 6 tags."""

    def _parse(raw: str) -> list:
        start, end = raw.find("["), raw.rfind("]") + 1
        if start != -1 and end > start:
            try:
                tags = json.loads(raw[start:end])
                return [str(t).strip() for t in tags if str(t).strip()]
            except Exception:
                pass
        return base

    # ── Try Gemini ────────────────────────────────────────────────────────────
    gem = _get_gemini_client()
    if gem:
        def _call_gem():
            return gem.models.generate_content(
                model=_GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(max_output_tokens=120),
            ).text
        try:
            return _parse(await asyncio.to_thread(_call_gem))
        except Exception as e:
            if not _is_quota_error(e):
                print(f"[ai_helper] Theme suggestion (Gemini) failed: {e}")
                return base
            print(f"[ai_helper] Gemini quota hit — falling back to Groq")

    # ── Fallback: Groq ────────────────────────────────────────────────────────
    try:
        return _parse(await asyncio.to_thread(_groq_complete, prompt, 120))
    except Exception as e:
        print(f"[ai_helper] Theme suggestion (Groq) failed: {e}")
        return base


async def summarize(title: str, description: str) -> str:
    prompt = f"""You are helping someone organize their personal knowledge library.

Title: {title}
Description: {description[:2000] if description else "Not provided"}

Write a concise 2-3 sentence summary covering:
1. What this is about and what tool/concept it focuses on
2. What the viewer/reader will learn or gain from it

Be specific and practical. If no description is available, infer from the title."""

    # ── Try Gemini ────────────────────────────────────────────────────────────
    gem = _get_gemini_client()
    if gem:
        def _call_gem():
            return gem.models.generate_content(
                model=_GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(max_output_tokens=220),
            ).text
        try:
            return await asyncio.to_thread(_call_gem)
        except Exception as e:
            if not _is_quota_error(e):
                print(f"[ai_helper] Summary (Gemini) failed: {e}")
                return ""
            print(f"[ai_helper] Gemini quota hit — falling back to Groq")

    # ── Fallback: Groq ────────────────────────────────────────────────────────
    try:
        return await asyncio.to_thread(_groq_complete, prompt, 220)
    except Exception as e:
        print(f"[ai_helper] Summary (Groq) failed: {e}")
        return ""


# ── Embeddings (Gemini only — Groq has no embedding API) ─────────────────────

def _embed_text_sync(text: str) -> list:
    """Returns a 3072-dim float list, or [] if Gemini is unavailable/over quota."""
    client = _get_gemini_client()
    if not client:
        return []
    try:
        result = client.models.embed_content(model=_EMBED_MODEL, contents=text)
        return list(result.embeddings[0].values)
    except Exception as e:
        print(f"[ai_helper] Embedding failed: {e}")
        return []


async def embed_text(text: str) -> list:
    """Async wrapper for _embed_text_sync."""
    return await asyncio.to_thread(_embed_text_sync, text)
