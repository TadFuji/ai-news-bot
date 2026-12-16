> 🇯🇵 [日本語版 README はこちら](README.md)

Before operating or changing this repository, read [handoff.md](handoff.md) and the [daily trigger, monitoring, and recovery guide](automation/README.md). news-clock checks every five minutes from 07:07 JST and normally starts the daily workflow around 07:10 JST. GitHub Actions performs the processing. Follow [AGENTS.md](AGENTS.md) and update the handoff after every change.

<p align="center">
  <h1 align="center">🤖 AI News Bot</h1>
  <p align="center">
    <strong>Global AI Intelligence → Japanese Morning Brief, Fully Automated</strong>
  </p>
  <p align="center">
    <a href="https://github.com/TadFuji/ai-news-bot/actions/workflows/daily_rss_gemini.yml"><img src="https://github.com/TadFuji/ai-news-bot/actions/workflows/daily_rss_gemini.yml/badge.svg" alt="Daily Pipeline"></a>
    <a href="https://github.com/TadFuji/ai-news-bot/actions/workflows/collect_candidates.yml"><img src="https://github.com/TadFuji/ai-news-bot/actions/workflows/collect_candidates.yml/badge.svg" alt="Candidate Collection"></a>
    <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT"></a>
    <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.10+-3776AB.svg?logo=python&logoColor=white" alt="Python 3.10+"></a>
    <a href="https://deepmind.google/technologies/gemini/"><img src="https://img.shields.io/badge/AI-gemini--4--hydrogen-4285F4.svg?logo=google&logoColor=white" alt="gemini-4-hydrogen"></a>
  </p>
  <p align="center">
    <a href="https://tadfuji.github.io/ai-news-bot/">📰 Live Portal</a> ·
    <a href="#-quickstart">⚡ Quickstart</a> ·
    <a href="#-architecture">🏗️ Architecture</a> ·
    <a href="#-contributing">🤝 Contributing</a>
  </p>
</p>

---

## 📖 Overview

AI News Bot is a **serverless, multi-stage news curation pipeline** that transforms the daily flood of global AI news into a concise, Japanese-language morning brief for technology leaders and business professionals.

**Key Value Proposition:** No servers to maintain, no databases to manage, no costs beyond API usage — the entire pipeline runs on GitHub Actions and deploys to GitHub Pages.

<p align="center">
  <img src="https://tadfuji.github.io/ai-news-bot/ogp_latest.jpg" alt="Auto-generated daily brief card" width="640">
  <br><sub>▲ Daily infographic from the website</sub>
</p>

### What It Does

| Stage | Time (JST) | Process | Output |
|-------|-----------|---------|--------|
| **Discovery** | Within 07:07 Stage 2 | Crawl 58 RSS feeds and score candidates (standalone 03:00 Stage 1 is manual only) | Raw candidates |
| **1st Pass** | Within 07:07 Stage 2 | Gemini analysis: translate, score, classify | Scored candidates |
| **2nd Pass** | 07:07 | Editorial curation: theme, commentary, dedup | Final Top 10 brief |
| **Delivery** | 07:07 | Send via LINE and update the website | Web, LINE |
| **Weekly** | Sun 09:47 schedule (may be delayed) | AI-written essay-style column | Column + LINE push |

### Delivery Channels

- 🌐 **[GitHub Pages Portal](https://tadfuji.github.io/ai-news-bot/)** — Dark-mode archive with OGP images, sitemap.xml, RSS feed, JSON-LD structured data, and static prerendering
- 📱 **LINE** — A single Flex carousel with headlines, article cards and links to the website

---

## 🏗️ Architecture

```mermaid
graph TD
    subgraph "Data Sources"
        RSS["58 RSS Feeds<br/>(ArXiv, HN, TechCrunch, NHK, China media, Workspace, etc.)"]
    end

    subgraph "Stage 1 — standalone run is manual only"
        COLLECT["collect_rss_gemini.py<br/>RSS Collection + Time Filter"]
        SCORE["Keyword Scoring<br/>(AI_KEYWORDS from config.py)"]
        GEMINI1["ai_client.py<br/>Gemini 1st Pass: Translate + Classify"]
    end

    subgraph "Stage 2 — 07:07 JST"
        FRESH["Fresh RSS Collection<br/>(catch late-breaking news)"]
        DEDUP["3-Day Deduplication<br/>(URL-based)"]
        GEMINI2["curate_morning_brief.py<br/>Gemini 2nd Pass: Editorial Curation"]
    end

    subgraph "Output Generation"
        BUILD["build_pages.py<br/>JSON + latest.json + global_latest.json"]
        DIST["distribute_daily.py<br/>LINE Distribution"]
    end

    subgraph "Delivery Channels"
        WEB["GitHub Pages"]
        LINE["LINE Messaging API"]
    end

    RSS --> COLLECT --> SCORE --> GEMINI1
    GEMINI1 -->|"candidates_*.json"| FRESH
    FRESH --> DEDUP --> GEMINI2
    GEMINI2 -->|"morning_brief_*.json"| BUILD
    GEMINI2 -->|"morning_brief_*.json"| DIST
    BUILD --> WEB
    DIST --> LINE

    style RSS fill:#1e293b,color:#e2e8f0
    style GEMINI1 fill:#4f46e5,color:#fff
    style GEMINI2 fill:#4f46e5,color:#fff
    style WEB fill:#059669,color:#fff
    style LINE fill:#06c755,color:#fff
```

### Resilience Design

- **Retry with Backoff** — Gemini API calls retry up to 2× with exponential backoff
- **Graceful Fallback** — On API failure, pre-translated fields (`title_ja`, `summary_ja`) are used
- **Health Monitoring** — Fallback triggers a LINE alert and `exit(1)` to turn GitHub Actions red
- **Deduplication** — 3-day rolling window prevents repeated articles

---

## 📂 Project Structure

```
ai-news-bot/
├── .github/workflows/          # GitHub Actions (daily, weekly, lint)
│   ├── collect_candidates.yml  #   Stage 1 (03:00 JST): RSS collection + 1st pass
│   ├── daily_rss_gemini.yml    #   Stage 2 (07:07 JST): Morning brief + delivery
│   ├── weekly_column.yml       #   Sunday column generation
│   ├── tests.yml               #   pytest on push/PR
│   └── lint.yml                #   ruff code quality checks
│
├── config.py                   # RSS sources (58), AI keywords, settings
├── rss_client.py               # RSS feed parser (feedparser wrapper)
├── article_extractor.py        # Article body extraction (trafilatura)
├── dedup.py                    # Semantic deduplication (Jaccard similarity)
│
├── collect_rss_gemini.py       # Stage 1: Collect + Score + 1st Gemini pass
├── ai_client.py                # Gemini API client (prompts, fallback logic)
├── curate_morning_brief.py     # Stage 2: 2nd Gemini pass + orchestration
├── collect_ai_news.py          # xAI Grok-based X research collection (experimental)
│
├── build_pages.py              # Static site generator (JSON/HTML for Pages)
├── distribute_daily.py         # Daily LINE delivery
├── line_notifier.py            # LINE Messaging API (Flex Message support)
│
├── generate_weekly_column.py   # AI-written weekly essay column
├── db_utils.py                 # Shared database utilities
├── save_to_db.py               # Daily news → SQLite/MySQL
├── save_global_news.py         # Global news → SQLite/MySQL
├── monitor_models.py           # Monthly AI model release tracker
│
├── app.py                      # Streamlit dashboard (local admin UI)
├── generators/                 # Web infographic, PDF report & video generators
├── tests/                      # pytest test suite
├── ai_news.db                  # SQLite database (accumulated articles)
├── docs/                       # GitHub Pages (published directory)
├── output/                     # Intermediate artifacts (gitignored)
│
├── .env.example                # Environment variable template
├── requirements.txt            # Python dependencies
├── CONTRIBUTING.md             # Contribution guidelines
├── HISTORY.md                  # Detailed changelog
└── LICENSE                     # MIT License
```

---

## ⚡ Quickstart

### Prerequisites

- Python 3.10+
- [Google AI Studio API Key](https://aistudio.google.com/apikey) (for Gemini)

### Installation

```bash
# Clone the repository
git clone https://github.com/TadFuji/ai-news-bot.git
cd ai-news-bot

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys
```

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GOOGLE_API_KEY` | ✅ | Google AI Studio API key for Gemini |
| `LINE_CHANNEL_ACCESS_TOKEN` | Optional | LINE Messaging API token |
| `LINE_USER_ID` | Optional | LINE target user/group ID |
| `GEMINI_IMAGE_API_KEY` | Optional | Generate an infographic for the daily web edition |
| `XAI_API_KEY` | Optional | xAI (Grok) API key (for X research collection) |


### Run Locally

```bash
# Stage 1: Collect and analyze news
python collect_rss_gemini.py

# Stage 2: Curate and distribute
python curate_morning_brief.py

# Generate weekly column
python generate_weekly_column.py

# Launch admin dashboard
streamlit run app.py
```

### Deploy via GitHub Actions

1. Fork this repository
2. Set `GOOGLE_API_KEY` in **Settings → Secrets → Actions**
3. Add LINE credentials for delivery and optionally set `GEMINI_IMAGE_API_KEY` for the daily infographic.
4. In this deployment, news-clock checks every five minutes from 07:07 JST and normally starts the daily run around 07:10 JST. The fallback schedule is 07:37 JST. Standalone Stage 1 is manual only. Forking does not configure news-clock. Read the [trigger contract](automation/README.md).

---

## 🧠 How the AI Curation Works

The system uses a carefully designed **dual-pass architecture** with gemini-4-hydrogen:

### 1st Pass — Analyst Mode (`ai_client.py`)

The AI acts as a **"Senior AI Trend Analyst"** targeting Japanese business leaders in their 40s. For each article, it:

- Translates title and summary to natural Japanese
- Assigns one of 7 categories (対話型AI / 画像・動画AI / 中国AI / ビジネス活用 / リスク・規制 / 日本市場 / 研究・技術)
- Generates a "So What?" analysis explaining business impact
- Scores importance on a 1-10 scale

### 2nd Pass — Editor Mode (`curate_morning_brief.py`)

The AI becomes an **editorial director**, selecting the final Top 10 from scored candidates:

- Generates a daily **theme** connecting the articles narratively
- Writes a **morning comment** (editorial voice)
- Creates **one-liner summaries** and **action items** for each article
- Ensures category diversity (no more than 3 from same category)

---

## 🔧 Configuration

### Adding RSS Sources

Edit `config.py` to add new feeds:

```python
RSS_FEEDS = [
    {"name": "Example", "url": "https://example.com/rss", "region": "US"},
    # ... 58 feeds currently configured (US/EU/China/Japan)
]
```

### Tuning AI Keywords

```python
AI_KEYWORDS = [
    "artificial intelligence", "machine learning", "LLM",
    "生成AI", "大規模言語モデル",
    # ... extensive keyword list
]
```

---

## 🤝 Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

**Areas where help is appreciated:**
- 🌐 New RSS feed sources (especially non-English/non-Japanese)
- 🧪 Unit tests for parsing and curation logic
- 🎨 GitHub Pages UI improvements
- 📊 Analytics dashboard features

---

## 📄 License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.

---

<p align="center">
  Built with ❤️ by <a href="https://github.com/TadFuji">Tad Fuji</a> · Powered by <a href="https://deepmind.google/technologies/gemini/">gemini-4-hydrogen</a>
</p>
