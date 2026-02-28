# XpatsInKuwait — Troubleshooting Guide

## WordPress Authentication Errors

### 401 Unauthorized
- Make sure you're using an **Application Password**, not your login password.
- Go to: WordPress Admin → Users → Your Profile → Application Passwords → Add New
- Copy the password exactly (with spaces) into `config.json`
- Confirm `wordpress.username` matches exactly (case-sensitive)

### 403 Forbidden
- Your user role needs `publish_posts` capability (Editor or Administrator)
- Check that the REST API is enabled: visit `https://yoursite.com/wp-json/` — it should return JSON

### SSL / Certificate errors
- If your site has SSL issues, temporarily test with `"verify_ssl": false` in config
- For production always keep SSL verification enabled

---

## Scraping Issues

### No articles found
- News sites change their HTML structure frequently. Check `logs/YYYY-MM-DD.log` for CSS selector errors.
- The scraper uses generic selectors — open the news site in browser, inspect the article list element, and update `news_scraper.py` selectors if needed.

### Cloudflare / Bot blocking
- Some sites (especially classifieds) use Cloudflare. If you get 403s from ads sources:
  - Add a delay: increase `sleep` time in `ads_scraper.py`
  - The scraper already rotates User-Agent headers
  - As a last resort, use a residential proxy

### Rate limiting
- Anthropic API: if you hit rate limits, reduce `max_articles_per_run` in config
- WordPress REST API: no rate limits by default, but shared hosting may throttle

---

## Windows Task Scheduler

### Task doesn't run at scheduled time
- Make sure your PC clock is set to **Kuwait timezone (UTC+3)**
- Or adjust `RUN_HOUR` in `scheduler_windows.py` to match your PC timezone
- Check Task Scheduler → History tab for error codes
- Run `python scheduler_windows.py --status` to verify the task is registered

### "Access denied" when installing task
- Right-click Command Prompt → **Run as Administrator**
- Then run `python scheduler_windows.py --install`

### Pipeline runs but nothing is posted
- Check `logs\task_scheduler.log` for Python errors
- Run `python scripts/run_pipeline.py --mode full` manually first to verify credentials work

---

## Duplicate Detection

The pipeline uses title similarity (difflib SequenceMatcher) to skip articles already posted.
- Threshold is set in config: `duplicate_similarity_threshold: 0.85`
- Lower it (e.g. 0.75) if too many articles are being skipped
- Raise it (e.g. 0.95) if duplicates are slipping through

---

## Log Files

- Daily run logs: `logs/YYYY-MM-DD.log`
- Task Scheduler wrapper log: `logs/task_scheduler.log`

Logs rotate automatically — files older than 30 days are deleted on each run.
