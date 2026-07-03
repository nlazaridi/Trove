# 🗃️ Trove — AI Knowledge Library

A personal desktop app to save, organize, and search anything worth revisiting — YouTube videos, articles, GitHub repos, PDFs, and more. Runs entirely on your machine.

---

## Features

- **Save anything** — paste a URL (YouTube, GitHub, articles, Reddit…) or upload a file (PDF, text, image, video)
- **AI summaries & tags** — auto-generated on save using Gemini or Groq
- **Semantic search** — describe what you're looking for in natural language
- **Sort & filter** — by type, date added, upload date, views, or theme tags
- **Reminders** — set a review date; get a banner when items are due
- **Status tracking** — Unwatched / In Progress / Watched
- **Manual type override** — reclassify any item to the correct type (video, article, GitHub, PDF…)

---

## Setup

### 1. Clone the repo

```bash
git clone <repo-url>
cd trove
```

### 2. Create a virtual environment and install dependencies

```bash
python -m venv venv
venv\Scripts\pip install -r requirements.txt
```

### 3. Configure API keys

Copy `.env.example` to `.env` and fill in at least one key:

```bash
copy .env.example .env
```

```env
GEMINI_API_KEY=your_gemini_key_here   # https://aistudio.google.com/
GROQ_API_KEY=your_groq_key_here       # https://console.groq.com/  (optional fallback)
```

Trove tries Gemini first; falls back to Groq on quota errors. If neither key is set, it still works — just without AI summaries and semantic search.

### 4. Launch

**Double-click `Trove.vbs`** — starts the server silently and opens the app in your browser at `http://localhost:47832`.

Or run from terminal (shows server logs):

```bash
python run.py
```

To create a Desktop shortcut (Windows only):

```bash
python install_shortcut.py
```

---

## Second-brain vault sync (optional)

When you add a source, Trove can also write it into your second-brain vault as a
compiled knowledge note (YouTube videos are grounded in the transcript). This runs in
the background and never blocks or breaks saving.

It activates automatically when:
- Trove runs under **Python 3.10+** (required by `claude-agent-sdk`),
- the vault exists (`SECOND_BRAIN_PATH`, else `~/Desktop/AdviceRobo/second-brain`),
- `claude-agent-sdk` is installed (in `requirements.txt`), and
- the Claude Code CLI is installed and logged in (no API key needed for personal use).

If any of these is missing, Trove logs a skip and saves the item as usual. The vault
write itself is performed by the `ingest` skill; Trove does not commit the vault.

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python · FastAPI · Uvicorn |
| Database | SQLite |
| AI | Google Gemini 2.5 Flash · Groq (Llama 3.3 70B) |
| Metadata | yt-dlp · BeautifulSoup |
| Frontend | Vanilla JS · HTML/CSS (single file, no build step) |

---

## Project structure

```
trove/
├── main.py              # FastAPI app & routes
├── database.py          # SQLite helpers
├── ai_helper.py         # Gemini / Groq integration
├── metadata_fetcher.py  # URL scraping (yt-dlp + og: tags)
├── run.py               # Server entry point
├── Trove.vbs            # Silent Windows launcher
├── install_shortcut.py  # Creates a Desktop shortcut
├── static/
│   └── index.html       # Full frontend (single-page app)
├── uploads/             # User-uploaded files (gitignored)
├── .env.example         # API key template
└── requirements.txt
```
