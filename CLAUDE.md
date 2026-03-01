# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Automated content pipeline for **xpatsinkuwait.com** that scrapes Kuwait & GCC news and classified ads, rewrites them with AI (Gemini or Claude), generates featured images, and publishes to WordPress via REST API. Includes a browser-based dashboard and Windows Task Scheduler integration.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run full pipeline (news + ads)
python scripts/run_pipeline.py --mode full

# Run news only or ads only
python scripts/run_pipeline.py --mode news
python scripts/run_pipeline.py --mode ads

# Dry run (simulates without posting to WordPress)
python scripts/run_pipeline.py --mode full --dry-run

# Scrape-only (save candidates for manual review)
python scripts/run_pipeline.py --mode news --stage scrape --output articles.json

# Process pre-selected candidates
python scripts/run_pipeline.py --mode news --stage process --input articles.json

# Test individual components
python scripts/test_news_scraper.py
python scripts/test_ads_scraper.py
python scripts/test_image_gen_isolated.py
python scripts/list_gemini_models.py

# Task Scheduler (run as Administrator)
python scheduler_windows.py --install   # Daily 11 PM Kuwait time
python scheduler_windows.py --status
python scheduler_windows.py --run-now
python scheduler_windows.py --remove
```

## Architecture

### Pipeline Flow

```
News Sources (Kuwait Times, Arab Times, Times of Kuwait, Gulf News, Khaleej Times)
Ads Sources  (OpenSooq Kuwait, 4Sale Kuwait)
        ↓
    [Scrape] → Score by expat relevance → Deduplicate against WordPress
        ↓
    [Rewrite] via Gemini or Claude (prefers Anthropic if both keys present)
        ↓
    [Generate Images] Gemini Imagen → Pollinations.ai → Pexels (fallback chain)
        ↓
    [Post to WordPress] via REST API with featured image attached
```

### Core Scripts (all in `scripts/`)

- **`run_pipeline.py`** — Main orchestrator. Supports `--mode full|news|ads`, `--stage full|scrape|process`, `--dry-run`. Writes results to `logs/latest_results.json` and daily logs to `logs/YYYY-MM-DD.log`.
- **`config_loader.py`** — Loads and validates `references/config.json`. All scripts import `load_config()` from here.
- **`news_scraper.py`** — Scrapes 5 news sources via CSS selectors. Scores articles 0-100 by expat relevance keywords (visa, residency, iqama = +15; law, rent, job = +10). Returns top N articles.
- **`ads_scraper.py`** — Scrapes OpenSooq (JSON-LD parsing) and 4Sale (CSS selectors). Auto-categorizes ads (Accommodation, Jobs, Cars, Electronics, Services). Fetches detail pages for full descriptions and phone numbers.
- **`rewriter.py`** — Rewrites articles (300-500 words with "What This Means for Expats" section) and ads (2-3 sentences). Preserves prices and phone numbers verbatim in ads. Rate-limited with exponential backoff.
- **`wp_poster.py`** — WordPress REST API client. Handles auth (Application Passwords), category management, duplicate detection (difflib SequenceMatcher, 0.85 threshold against 50 recent posts), and posting.
- **`image_generator.py`** — Three-tier fallback: Gemini Imagen → Pollinations.ai (free) → Pexels. Optimizes images to 800px/70% JPEG before uploading to WordPress media library.
- **`server.py`** — Optional Flask API server for the dashboard. Endpoints: `/api/run`, `/api/status`, `/api/results`, `/api/config`.

### Dashboard (`dashboard/`)

- **`pipeline.html`** — Browser-based control panel. No backend required for basic use — stores config in localStorage. For actual WordPress posting, uses the Flask server or Python CLI.
- **`analytics.html`** — Stats dashboard reading from localStorage and `logs/latest_results.json`.

### Configuration

Credentials live in `references/config.json` (gitignored). Copy from `config.example.json`. Required: WordPress URL/username/app_password and at least one AI key (gemini or anthropic). Optional: pexels API key, pipeline tuning params (max_articles_per_run, duplicate_similarity_threshold, etc.).

## Key Patterns

- **Graceful degradation everywhere**: missing API key → use alternative provider; image gen fails → try next in fallback chain; scraper fails → log warning and continue. Pipeline never hard-fails on a single component.
- **AI provider routing**: if both Gemini and Anthropic keys are configured, Anthropic is preferred. Falls back to Gemini on failure. All content in a single run uses the same provider for consistency.
- **Rate limiting**: Gemini has 10s delays between calls (15 req/min free tier), Claude uses 2s delays. Retry logic: 3 attempts with exponential backoff (20s, 35s, 50s).
- **Phone/price preservation**: Ad rewriting prompts explicitly instruct the model to keep prices and phone numbers exactly as scraped. Phone extraction uses regex for Kuwait formats (+965, 9xxx, 6xxx, 2xxx).
- **Duplicate detection**: Title similarity via `difflib.SequenceMatcher` at 0.85 threshold against the 50 most recent WordPress posts.
- **CSS selector fragility**: News sites change HTML structure frequently. When no articles are found, inspect the source site and update selectors in `news_scraper.py`. The log shows which selectors were tried.

## Scheduler

`scheduler_windows.py` creates a Windows Task Scheduler job that runs at 23:00 Kuwait time (UTC+3). It generates a batch file (`run_pipeline_scheduled.bat`) that activates the venv and runs the full pipeline. Assumes the Windows clock matches Kuwait timezone — adjust `RUN_HOUR` constant if running on a different timezone.
