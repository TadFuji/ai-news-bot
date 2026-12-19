# AI News Bot architecture

The [daily workflow](../.github/workflows/daily_rss_gemini.yml) runs collection, two Gemini text passes, LINE delivery and website generation in a single GitHub Actions job. GitHub Pages serves `/docs` from `main`. All issue dates use Japan Standard Time.

## From a request to a published issue

The external scheduler `news-clock` checks every five minutes, starting with the first check at or after 07:07 JST. It normally creates the daily request around 07:10. The backup schedule is 07:37 JST. These times describe triggers. Delivery follows processing.

```mermaid
sequenceDiagram
    participant C as news-clock
    participant G as GitHub main
    participant A as Daily job
    participant M as Gemini
    participant L as LINE
    participant P as Pages
    C->>G: Add the dated request
    G->>A: Start on request push
    A->>G: Check the latest issue and delivery record
    alt Already published
        A->>A: Skip delivery
    else Start record only
        A->>A: Stop for review
    else Eligible to run
        A->>A: Collect from 63 feeds and select up to 55 items
        A->>M: Translate, classify and score
        M-->>A: Retain up to 35 candidates
        A->>A: Deduplicate and compare earlier coverage
        A->>M: Edit the morning brief
        M-->>A: Proposed issue
        A->>A: Check evidence and select up to 10 stories
        A->>G: Push the delivery-start record
        G-->>A: Confirm the push
        A->>L: Attempt delivery
        A->>A: Build the site and snapshot public files
        A->>G: Save results
        G->>P: Publish the saved web edition
    end
```

The diagram follows a normal request. The same [entry checks](../automation/daily_gate.py) apply to the backup schedule and an ordinary manual dispatch. The job checks out the latest `main`. It validates a push request against its original commit. Normal runs must start between 07:00 inclusive and 22:00 exclusive. The daily concurrency group serializes competing runs.

The [standalone collector](../.github/workflows/collect_candidates.yml) is manual only. Each daily job [starts its own collector](../automation/collection_runner.py). Candidate JSON in `output/` is local to the checkout and cannot be assumed to survive between jobs.

## Collection and editorial decisions

1. **Feed selection.** [`morning_feeds()`](../config.py) returns 63 RSS or Atom feeds by default. It combines 58 base feeds with five feeds that require [explicit AI relevance](../reader_feeds.py). A valid nonempty root `feeds.json` replaces the whole list. [The RSS client](../rss_client.py) fetches in parallel.
2. **Candidate pool.** [The collector](../collect_rss_gemini.py) applies a 24-hour filter and scores relevance, source tier, freshness and reader context. It selects up to 55 items. [Article extraction](../article_extractor.py) attempts to retrieve text, tables and source links for the first 30. RSS summaries supply context when extraction fails.
3. **First pass.** [The Gemini client](../ai_client.py) requests structured Japanese summaries and classifications from `gemini-4-hydrogen`. [Ranking](../reader_ranking.py) converts six 0–5 ratings to a score out of 100. The weights are reader impact 30, practical use 20, novelty 15, source reliability 15, relevance in Japan 10 and long-term impact 10. Complete ratings take precedence. Up to 35 candidates are saved per collection.
4. **Second pass.** [The editor](../curate_morning_brief.py) removes URLs from the last three days, [groups similar headlines](../dedup.py) and compares [seven days of coverage](../news_history.py). Gemini proposes a theme, commentary and stories. Candidate URLs constrain the selection. The editor prefers at most two stories per source and may relax this when alternatives run out.
5. **Review.** [Editorial checks](../editorial_review.py) and [service terms](../service_terms.py) compare selected claims with available excerpts. The checks cover such details as units, fees, availability and language support. They cannot establish every claim. Replacements also undergo review. With zero qualifying stories the job stops before the delivery record. Otherwise it sends up to ten.
6. **Reader context.** [Reading guides](../reader_guide.py), [exercises and comparisons](../daily_extras.py) and [editorial perspective](../reader_perspective.py) add context. The last module can consult 30 days of local issues. Only seven days of coverage are used for the editorial prompt. [Community signals](../sister_signals.py) and [discussion links](../discussion.py) are optional.

## State and delivery

| Location | Purpose |
| --- | --- |
| `automation/requests/YYYY-MM-DD.json` | A dated trigger. Its presence alone says nothing about completion. |
| `automation/delivery-state/YYYY-MM-DD.json` | Records the run and attempt before LINE. An unconfirmed push prevents sending. The record alone cannot prove receipt. |
| `output/` | Intermediate candidates, private excerpts and the selected report on the runner. The public issue omits the private excerpts. |
| `docs/YYYY-MM-DD.json` | Published issue and same-day guard. Preserve it during recovery. |
| `docs/latest.json`, `docs/archive.json`, `docs/index.html` | Latest issue, searchable archive and prerendered homepage. The builder also updates the sitemap, RSS feed and column index. |
| `health/` and `usage/` | Feed health and usage records when available. Neither is evidence of delivery. |

[The pre-send guard](../automation/delivery_guard.py) must finish before [the daily sender](../distribute_daily.py) can call [LINE](../line_notifier.py). The sender uses a push to the configured recipient. It normally builds one Flex carousel with up to eight cards and reduces its size when needed. Construction failures and non-timeout errors can lead to a text fallback. A timeout leaves acceptance uncertain, so no text retry follows.

[The site builder](../build_pages.py) runs after the LINE attempt, even if sending failed. It prepares HTML, JSON and JSON-LD using escaping and URL validation. For the matching latest report, the daily job can request an [infographic](../generators/infographic_maker.py). Standalone builds skip generation. The site hides unavailable issue images and uses a separate fixed card for link previews.

### LINE link previews

[The shared URL helper](../share_preview.py) uses the first 12 hex digits of the SHA-256 of [the fixed card](ogp_card.jpg) as `v`. The builder adds it to both `og:image` and `twitter:image`. When replacing the card, update the two tags in [index.html](index.html) in the same commit. [The preview tests](../tests/test_share_preview.py) check the published HTML and the next build.

LINE shares start with the issue URL (`?json=YYYY-MM-DD.json&v=…`) and append `#rank-N` for an individual story. The web page reads the version from its Open Graph tag. Links copied from a story use the same URL. The original source and bookmark key are unchanged. Use `?v=…` alone for a link that always opens the latest edition. The new URLs allow a fresh preview lookup. Existing messages and previews cached by LINE cannot be updated by publishing the site.

The production job uses Git for durable records. The historical `ai_news.db` and [retired utilities](../_archive/) are outside the delivery path. The optional [feedback preview](../feedback_local.py) uses local SQLite, in memory by default. The public site has no voting endpoint.

## Failure handling

| Operation | Limit and response |
| --- | --- |
| Collection subprocess | Up to two attempts of 600 seconds each. A failed child can leave usable candidates. Without candidates, the parent stops. |
| Daily Gemini text generation | Each pass allows one initial call and up to three retries, with waits of 2, 4 and 8 seconds. Defaults are two Flex attempts followed by two Standard attempts, with thinking level `LOW`. Fatal key errors stop early. The collector timeout can end the first pass sooner. |
| Editorial fallback | If the second pass fails, the editor reviews fallback candidates. A delivered fallback issue triggers an attempted LINE alert and a nonzero exit. LINE failure also yields a nonzero exit after the website update attempt. |
| Save after delivery | [The save helper](../automation/save_brief.py) snapshots public files and attempts to persist changes up to three times, waiting 5 and 15 seconds before retries. It checks remote history before writing. A conflict stops the rebase. Saving never calls a generator or sender. |
| Recovery | If saving fails with a snapshot ready, the workflow attempts to upload the public files as an Actions artifact with seven-day retention. Check the actual artifact, LINE log, remote files and Pages deployment separately. |

A failed job may have already sent the issue. A successful job may have skipped it. Follow the [recovery guide](../automation/README.md) before taking action. Preserve requests, start records and published issues.

## Sunday column and manual X publication

The [weekly workflow](../.github/workflows/weekly_column.yml) is scheduled for Sunday at 09:47 JST. [The generator](../generate_weekly_column.py) reads recent daily issues, writes the weekly column and includes [explicit follow-ups](../weekly_followup.py) from 7, 30 and 90 days ago when available. It writes Markdown and text under `docs/columns/` before attempting a LINE card. The dated Markdown file guards against duplicate generation. The weekly workflow saves its own results. A subsequent site build converts the Markdown into column JSON and updates `columns.json`.

Neither workflow posts to X. An independent Mac project reads the published JSON and prepares a draft and cover for the author to post manually.

[日本語 README](../README.md) · [English README](../README_EN.md) · [Operations](../automation/README.md) · [Handoff](../handoff.md)
