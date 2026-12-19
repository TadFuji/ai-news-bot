# AI News Bot | AIニュースTOP10

[Morning brief](https://tadfuji.github.io/ai-news-bot/) · [Archive](https://tadfuji.github.io/ai-news-bot/archive.html) · [Sunday column](https://tadfuji.github.io/ai-news-bot/column.html) · [RSS](https://tadfuji.github.io/ai-news-bot/feed.xml) · [日本語](README.md)

AI News Bot publishes a Japanese morning brief with up to ten AI stories. Each story links to its source and explains what readers can do with the news. A product announcement, for example, can raise two separate questions. Can people in Japan use the product? Does it support Japanese?

The daily workflow reads **63 feeds** by default. Gemini 4 Hydrogen (`gemini-4-hydrogen`) analyzes candidates and edits the brief. The pipeline checks selected claims against source excerpts, sends the issue via **LINE**, then updates the website on **GitHub Pages**.

## Publication schedule

| Japan Standard Time | What happens |
| --- | --- |
| Daily from 07:07 | An external scheduler, `news-clock`, checks every five minutes. It usually submits a request around 07:10, which starts collection in GitHub Actions. |
| After editing | The workflow attempts LINE delivery, then builds the web edition. Arrival time depends on how long collection and editing take. |
| Daily at 07:37 | The backup schedule runs the same checks. An existing issue skips delivery. A delivery-start record without an issue stops the run for review. |
| Sundays at 09:47 | The weekly workflow is scheduled to start. Its column reviews the week and looks for follow-ups to stories from 7, 30 and 90 days ago. |

- **Website** — Switch between headlines and full summaries, bookmark stories and search past issues. The site shows an infographic only when one is available for the current issue.
- **LINE** — The configured recipient normally gets one Flex message with up to eight cards for the morning brief or one card for the Sunday column.
- **X** — Both workflows leave publication to the author. A separate Mac project, `outbox-import`, prepares a draft and cover from the public JSON for manual posting.

## How stories are chosen

| Step | What the workflow does |
| --- | --- |
| Discovery | [The default feed list](config.py) combines 58 base feeds with five additional feeds. Only AI-related stories qualify from ITmedia Enterprise, MONOist, Japan’s Digital Agency, the Tokyo Metropolitan Government and METR. |
| Filtering | [The collector](collect_rss_gemini.py) considers the past 24 hours and selects up to 55 items using source tiers, recency and keywords. It attempts to extract article text for the top 30. |
| First pass | [Gemini](ai_client.py) produces Japanese headlines and summaries, classifies and scores stories, and retains up to 35 candidates. |
| Second pass | [The editor](curate_morning_brief.py) excludes URLs published during the previous three days, groups reports of the same event and compares candidates with seven days of coverage. |
| Review | [Editorial checks](editorial_review.py) screen replacements as well as initial picks. The editor aims for no more than two stories per source and can relax that target to fill the issue. It publishes up to ten stories and stops before sending if none qualify. |

[The scoring rubric](reader_ranking.py) assigns 30 points to the impact on readers’ decisions, 20 to immediate usefulness, 15 to novelty, 15 to source reliability, 10 to relevance in Japan and 10 to long-term effects. Each rating starts on a 0–5 scale. The weighted total is out of 100. Candidates with complete ratings take priority. The earlier importance score applies only when the entire batch lacks those ratings.

### What readers see

- **Evidence and limits.** The pipeline compares figures, units, dates, fees and language support with the headline and opening text, or with the RSS summary if extraction fails. Older candidates may lack excerpts and skip this check. The checks cover only selected claims.
- **Reading guide.** Up to four suggestions help readers choose where to start. The top three headlines serve as a fallback. The brief labels the reason for the lead story as editorial judgment.
- **Practical use.** A daily exercise includes a prompt and a way to check the result. A comparison appears only when the source material supports comparable terms for different products.
- **Context.** Follow-ups link back to earlier issues. The editorial perspective can draw on 30 days of coverage. Links to Hacker News or Reddit appear when a discussion can be matched to the source.

## Preview and test locally

Use Python 3.11 to match GitHub Actions. You can serve the checked-in edition and run tests without API credentials.

```bash
git clone https://github.com/TadFuji/ai-news-bot.git
cd ai-news-bot
python3.11 -m http.server 8765 --bind 127.0.0.1 --directory docs
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Press Ctrl+C to stop the server. To run the tests from the same directory on macOS or Linux, use these commands.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ci.txt
python -m pytest tests/ -q
```

**Avoid running the daily or weekly delivery scripts with production credentials.** They can send real messages and incur API charges.

### Optional local feedback preview

Run `python feedback_local.py` and open [http://127.0.0.1:8795/](http://127.0.0.1:8795/). Counts stay in memory by default. The public website has no voting endpoint. For a persistent local experiment, point `NEWS_FEEDBACK_DB` to a private `.db` file outside the repository. Keep it unset in GitHub Actions. [The feedback module](reader_feedback.py) uses seven completed days of counts to break ties only when the sample is large enough.

## Deployment notes

- The [daily workflow](.github/workflows/daily_rss_gemini.yml) runs collection and delivery in one job. The [standalone collector](.github/workflows/collect_candidates.yml) runs manually. Forking this repository does not set up `news-clock`.
- GitHub Pages publishes `/docs` from `main`. Both the daily and [weekly](.github/workflows/weekly_column.yml) workflows need permission to write results to `main`. Review the recipient and the embedded site URLs before running your own deployment.
- [config.py](config.py) defines the feed lists and keywords. A valid, nonempty `feeds.json` at the repository root replaces the entire default list, including the five additional feeds.
- [The archive](_archive/) contains the retired dashboard and database utilities. The production brief runs without SQLite.

| GitHub Actions secret | Purpose |
| --- | --- |
| `GOOGLE_API_KEY` | Text generation for the daily and weekly editions |
| `LINE_CHANNEL_ACCESS_TOKEN` and `LINE_USER_ID` | Both are required to send to the configured LINE recipient |
| `GEMINI_IMAGE_API_KEY` | Optional image generation for the daily web edition |

### When a run fails

Each daily Gemini text pass allows **four attempts including the first**. By default, the first two use Flex and the next two use Standard. Certain errors, including invalid API keys, stop attempts early. LINE can fall back to text if it cannot build a card or encounters a non-timeout send error. A timeout leaves delivery uncertain, so the sender skips the text fallback.

Check LINE delivery and web publication separately. If saving fails after a successful send, look for the public recovery files in Actions. Rerunning delivery can send a duplicate. See the [operations and recovery guide](automation/README.md).

[Architecture](docs/ARCHITECTURE.md) · [Handoff](handoff.md) · [Agent instructions](AGENTS.md) · [History](HISTORY.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
