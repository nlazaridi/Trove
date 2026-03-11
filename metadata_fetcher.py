import yt_dlp
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse


def fetch(url: str) -> dict:
    """Fetch metadata for any URL.
    1. Tries yt-dlp (YouTube, Vimeo, Twitter/X, etc.)
    2. Falls back to HTML og: meta scraping (articles, blogs, Reddit, GitHub…)
    """
    # ── Try yt-dlp first ─────────────────────────────────────────────────────
    ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("title"):   # yt-dlp got something meaningful
                return {
                    "title":       info.get("title") or "",
                    "thumbnail":   info.get("thumbnail") or "",
                    "description": (info.get("description") or "")[:3000],
                    "uploader":    info.get("uploader") or "",
                    "duration":    info.get("duration"),
                    "item_type":   "video",
                    "view_count":  info.get("view_count"),
                    "upload_date": info.get("upload_date"),
                }
    except Exception:
        pass

    # ── Fallback: HTML og: meta scraping ─────────────────────────────────────
    return _fetch_html_meta(url)


def _fetch_html_meta(url: str) -> dict:
    """Scrape og: / standard meta tags from any webpage."""
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0 Safari/537.36"
            )
        }
        r = requests.get(url, headers=headers, timeout=12, allow_redirects=True)
        r.raise_for_status()
        soup = BeautifulSoup(r.content, "html.parser")

        def og(prop: str) -> str:
            tag = (
                soup.find("meta", property=f"og:{prop}")
                or soup.find("meta", attrs={"name": f"og:{prop}"})
                or soup.find("meta", attrs={"name": prop})
            )
            return (tag.get("content", "") if tag else "").strip()

        title = (
            og("title")
            or (soup.title.string.strip() if soup.title else "")
            or url
        )
        description = og("description") or ""
        image = og("image") or ""
        domain = urlparse(url).netloc.replace("www.", "")

        if "github.com" in domain:
            detected_type = "github"
        else:
            detected_type = "article"

        return {
            "title":       title,
            "thumbnail":   image,
            "description": description[:3000],
            "uploader":    domain,
            "duration":    None,
            "item_type":   detected_type,
            "view_count":  None,
            "upload_date": None,
        }
    except Exception as e:
        print(f"[metadata_fetcher] HTML scraping failed: {e}")
        return {
            "title": "", "thumbnail": "", "description": "",
            "uploader": "", "item_type": "article",
            "view_count": None, "upload_date": None,
        }
