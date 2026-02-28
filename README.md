# XpatsInKuwait — Content Automation Suite

Automated daily content pipeline for **xpatsinkuwait.com** — searches Kuwait & GCC news, rewrites articles as expat-friendly blog posts, scrapes classified ads, and posts everything to WordPress via REST API. Includes a browser dashboard for monitoring and control.

---

## Project Structure

```
xpatsinkuwait/
│
├── dashboard/
│   ├── pipeline.html       ← Open this in your browser to run & monitor the pipeline
│   └── analytics.html      ← Analytics & site health (reads data from pipeline.html)
│
├── scripts/
│   ├── run_pipeline.py     ← Main entry point (run this from command line)
│   ├── news_scraper.py     ← Scrapes Kuwait Times, Arab Times, Gulf News, Khaleej Times
│   ├── ads_scraper.py      ← Scrapes OpenSooq, 4Sale Kuwait classified ads
│   ├── rewriter.py         ← Rewrites content using Claude API
│   ├── wp_poster.py        ← Posts to WordPress via REST API
│   └── config_loader.py    ← Shared config utility
│
├── references/
│   ├── config.example.json ← Copy this to config.json and fill in your credentials
│   ├── config.json         ← YOUR credentials (gitignored, never commit this)
│   └── troubleshooting.md  ← Common issues and fixes
│
├── logs/                   ← Auto-created. Daily log files (YYYY-MM-DD.log)
│
├── scheduler_windows.py    ← Installs the daily 11 PM Windows Task Scheduler job
└── requirements.txt        ← Python dependencies
```

---

## Quick Setup (Windows)

### Step 1 — Install Python dependencies

```bat
pip install -r requirements.txt
```

### Step 2 — Configure credentials

```bat
copy references\config.example.json references\config.json
```

Edit `references\config.json` with:
- **WordPress URL** — e.g. `https://xpatsinkuwait.com`
- **WP Username** — your WordPress admin username
- **App Password** — create one at WP Admin → Users → Profile → Application Passwords
- **Anthropic API Key** — from https://console.anthropic.com

### Step 3 — Test the pipeline (dry run first)

```bat
python scripts\run_pipeline.py --mode full --dry-run
```

This simulates the full pipeline without posting anything to WordPress. Check the output.

### Step 4 — Run for real

```bat
python scripts\run_pipeline.py --mode full
```

### Step 5 — Install daily schedule (11:00 PM Kuwait time)

Run this **as Administrator**:

```bat
python scheduler_windows.py --install
```

---

## Using the Dashboard

Open `dashboard\pipeline.html` in your browser (just double-click it — no server needed).

- The **Pipeline** tab lets you run the pipeline manually with visual progress
- The **Analytics** tab shows cumulative stats from all your pipeline runs
- Configuration is saved to browser localStorage — enter your credentials once

> The dashboard simulation mirrors exactly what `scripts/run_pipeline.py` does. Analytics data is shared between the two tabs via localStorage automatically.

---

## Pipeline Modes

| Command | What it does |
|---------|-------------|
| `--mode full` | Scrapes Kuwait + GCC news AND classified ads |
| `--mode news` | News articles only |
| `--mode ads`  | Classified ads only |
| `--dry-run`   | Add to any mode to simulate without posting |

---

## Pipeline Steps (Full Mode)

1. **Search Kuwait** — Fetches Kuwait Times, Arab Times, Times of Kuwait
2. **Search GCC** — Fetches Gulf News, Khaleej Times
3. **Score & Select** — Ranks by expat relevance score, deduplicates against existing WP posts
4. **Rewrite Content** — Claude claude-3-haiku-20240307 rewrites each article as 300-500 word expat-friendly post
5. **Post News** — Published to WordPress under "Kuwait News" or "GCC News" category
6. **Scrape Ads** — Fetches OpenSooq Kuwait + 4Sale Kuwait classifieds (max 5 ads)
7. **Fetch Details** — Gets phone numbers and full descriptions from ad detail pages
8. **Rewrite Ads** — Claude rewrites ad copy (prices & phones preserved verbatim)
9. **Post Ads** — Published to WordPress under "Classifieds" category

---

## Scheduler Commands

```bat
python scheduler_windows.py --install    # Install daily 11 PM task (run as Admin)
python scheduler_windows.py --status     # Check if task is registered
python scheduler_windows.py --run-now   # Trigger the task immediately
python scheduler_windows.py --remove     # Remove the scheduled task
```

Logs → `logs\task_scheduler.log`

> **Timezone note:** The scheduler assumes your Windows PC clock is set to Kuwait time (UTC+3). If your PC is on a different timezone, adjust `RUN_HOUR` in `scheduler_windows.py` accordingly (e.g. `RUN_HOUR = 20` for UTC).

---

## Troubleshooting

See `references\troubleshooting.md` for fixes for:
- WordPress 401 / 403 errors
- News sites not returning articles (selector changes)
- Cloudflare blocks on classifieds sites
- Task Scheduler not firing
- Rate limit handling

---

## API Usage

Each full pipeline run uses approximately:
- **8–10 Claude API calls** (3 article rewrites × 2 calls + 5 ad rewrites)
- Model: `claude-3-haiku-20240307` (fastest and most cost-effective)
- Estimated cost per run: ~$0.05–0.10 USD

---

## Requirements

- Python 3.10+
- Windows 10/11 (for Task Scheduler; scripts work on any OS)
- WordPress site with REST API enabled and Application Passwords enabled
- Anthropic API key
