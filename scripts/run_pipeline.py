"""
run_pipeline.py — XpatsInKuwait content pipeline using Google Gemini

Usage:
    python scripts/run_pipeline.py --mode full
    python scripts/run_pipeline.py --mode news
    python scripts/run_pipeline.py --mode ads
    python scripts/run_pipeline.py --mode full --dry-run
"""
import argparse, logging, sys, time, json
from datetime import date, datetime
from pathlib import Path

ROOT_DIR = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from config_loader import load_config
from news_scraper import scrape_kuwait_news, scrape_gcc_news, select_top_articles
from ads_scraper import scrape_all_ads, fetch_ad_details
from rewriter import rewrite_all_articles, rewrite_all_ads
from wp_poster import WordPressClient
from image_generator import generate_and_attach_image

LOG_DIR = ROOT_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

def setup_logging():
    log_file = LOG_DIR / f"{date.today().isoformat()}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )
    for lib in ("urllib3", "requests", "httpx", "httpcore"):
        logging.getLogger(lib).setLevel(logging.WARNING)

def cleanup_old_logs():
    cutoff = time.time() - 30 * 86400
    for f in LOG_DIR.glob("*.log"):
        if f.stat().st_mtime < cutoff:
            f.unlink()

def news_category(article):
    return "Kuwait News"


def run_news_pipeline(cfg, wp, dry_run, stage="full", input_candidates=None):
    logger = logging.getLogger(__name__)
    results = {"articles_found":0,"articles_posted":0,"articles_skipped":0,"api_calls":0,"images":0}
    gemini_key = cfg.get("gemini", {}).get("api_key")
    anthropic_key = cfg.get("anthropic", {}).get("api_key")
    pexels_key = cfg.get("pexels", {}).get("api_key")

    unique = []

    if stage in ["full", "scrape"]:
        logger.info("\n" + "="*50)
        logger.info("STEP 1 — Scraping news sources")
        logger.info("="*50)
        all_articles = scrape_kuwait_news()

        gcc = scrape_gcc_news()
        if gcc:
            all_articles.extend(gcc)

        results["articles_found"] = len(all_articles)
        logger.info(f"\nTotal articles in pool: {len(all_articles)}")

        logger.info("\n" + "="*50)
        logger.info("STEP 3 — Scoring and selecting top articles")
        logger.info("="*50)
        
        # If scraping for manual selection, get more candidates
        limit = 50 if stage == "scrape" else cfg["pipeline"].get("max_articles_per_run", 3)
        top = select_top_articles(all_articles, n=limit)
        
        if not top:
            logger.warning("No articles found.")
            return results, []

        logger.info("\nChecking for duplicates against WordPress...")
        # Try to get recent posts even in dry run if possible
        existing = wp.get_recent_post_titles(100)
        threshold = cfg["pipeline"].get("duplicate_similarity_threshold", 0.85)
        
        for a in top:
            is_dupe = wp.is_duplicate(a["title"], existing, threshold)
            a["is_duplicate"] = is_dupe # Mark it for UI
            if is_dupe and stage != "scrape":
                results["articles_skipped"] += 1
            else:
                unique.append(a)
        
        logger.info(f"After dedup: {len(unique)} unique articles to process")
        
        if stage == "scrape":
            # Return candidates (including marked duplicates for UI visibility)
            return results, top 

    elif stage == "process":
        unique = input_candidates or []
        logger.info(f"Processing {len(unique)} selected articles from input")

    if not unique:
        return results, []

    logger.info("\n" + "="*50)
    logger.info("STEP 4 — Rewriting articles")
    logger.info("="*50)
    rewritten = rewrite_all_articles(gemini_key, unique, anthropic_key=anthropic_key)
    results["api_calls"] += len(rewritten) * 2

    logger.info("\n" + "="*50)
    logger.info("STEP 5 — Posting to WordPress + generating featured images")
    logger.info("="*50)
    for article in rewritten:
        cat_id = wp.get_or_create_category(news_category(article))
        result = wp.post_article(article, cat_id, dry_run=dry_run)
        if result["success"]:
            if not dry_run:
                results["articles_posted"] += 1
                article["post_id"] = result.get("post_id")
                logger.info(f"\n  Generating featured image...")
                article = generate_and_attach_image(article, wp, gemini_api_key=gemini_key, pexels_api_key=pexels_key, dry_run=False)
                if article.get("media_id"):
                    results["images"] += 1
            else:
                logger.info(f"  [DRY RUN] Would generate featured image")
    return results, rewritten


def run_ads_pipeline(cfg, wp, dry_run, stage="full", input_candidates=None):
    logger = logging.getLogger(__name__)
    results = {"ads_found":0,"ads_posted":0,"api_calls":0}
    gemini_key = cfg.get("gemini", {}).get("api_key")
    anthropic_key = cfg.get("anthropic", {}).get("api_key")

    enriched = []

    if stage in ["full", "scrape"]:
        logger.info("\n" + "="*50)
        logger.info("STEP 6 — Scraping classified ads")
        logger.info("="*50)

        # If scraping for manual selection, get more ads
        max_ads = 20 if stage == "scrape" else cfg["pipeline"].get("max_ads_per_run", 5)
        raw = scrape_all_ads(max_per_source=10, max_total=max_ads)
        results["ads_found"] = len(raw)
        if not raw:
            logger.warning("No ads found.")
            return results, []

        logger.info("\n" + "="*50)
        logger.info("STEP 7 — Fetching ad detail pages")
        logger.info("="*50)
        enriched = fetch_ad_details(raw, max_ads=max_ads)

        # WordPress duplicate check for ads
        logger.info("\nChecking ads for duplicates against WordPress...")
        existing_titles = wp.get_recent_post_titles(100)
        threshold = cfg["pipeline"].get("duplicate_similarity_threshold", 0.85)
        unique_ads = []
        for ad in enriched:
            is_dupe = wp.is_duplicate(ad["title"], existing_titles, threshold)
            ad["is_duplicate"] = is_dupe
            if is_dupe and stage != "scrape":
                results["ads_skipped"] = results.get("ads_skipped", 0) + 1
                logger.info(f"  Skipping duplicate ad: '{ad['title'][:50]}'")
            else:
                unique_ads.append(ad)
        enriched = unique_ads if stage != "scrape" else enriched
        logger.info(f"After dedup: {len(unique_ads)} unique ads to process")

        if stage == "scrape":
            return results, enriched

    elif stage == "process":
        enriched = input_candidates or []
        logger.info(f"Processing {len(enriched)} selected ads from input")
    
    if not enriched:
        return results, []

    logger.info("\n" + "="*50)
    logger.info("STEP 8 — Rewriting ads")
    logger.info("="*50)
    rewritten = rewrite_all_ads(gemini_key, enriched, anthropic_key=anthropic_key)
    results["api_calls"] += len(rewritten)

    logger.info("\n" + "="*50)
    logger.info("STEP 9 — Posting ads to WordPress")
    logger.info("="*50)
    cat_id = wp.get_or_create_category("Classifieds")
    for ad in rewritten:
        result = wp.post_ad(ad, cat_id, dry_run=dry_run)
        if result["success"] and not dry_run:
            results["ads_posted"] += 1
    return results, rewritten


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["full","news","ads"], default="full")
    parser.add_argument("--stage", choices=["full","scrape","process"], default="full")
    parser.add_argument("--input", help="Input JSON file for process stage")
    parser.add_argument("--output", help="Output JSON file for scrape stage")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    setup_logging()
    logger = logging.getLogger(__name__)
    if args.stage == "full": # Only cleanup logs on full runs to avoid wiping context
        cleanup_old_logs()

    start = datetime.now()
    logger.info("=" * 60)
    logger.info("  XpatsInKuwait Content Pipeline (Gemini)")
    logger.info(f"  Mode    : {args.mode.upper()}")
    logger.info(f"  Stage   : {args.stage.upper()}")
    logger.info(f"  Dry run : {'YES' if args.dry_run else 'NO'}")
    logger.info(f"  Started : {start.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    cfg = load_config()
    wp = WordPressClient(cfg["wordpress"]["url"], cfg["wordpress"]["username"], cfg["wordpress"]["app_password"])

    if not args.dry_run and args.stage != "scrape":
        logger.info("\nTesting WordPress connection...")
        if not wp.test_connection():
            logger.error("Cannot connect to WordPress. Check config.json.")
            sys.exit(1)
    else:
        # In dry run, we still try to connect for duplicate checking, but don't fail if it fails
        logger.info("[DRY RUN/SCRAPE] Attempting WordPress connection for read-only checks...")
        if wp.test_connection():
            logger.info("  Connection OK (Read-Only)")
        else:
            logger.warning("  Could not connect to WordPress. Duplicate detection will be skipped.")
        
    # Load inputs if processing
    input_data = {}
    if args.stage == "process":
        if not args.input:
            logger.error("Input file required for process stage")
            sys.exit(1)
        try:
            with open(args.input, "r", encoding="utf-8") as f:
                input_data = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load input file: {e}")
            sys.exit(1)

    total = {"articles_found":0,"articles_posted":0,"articles_skipped":0,"ads_found":0,"ads_posted":0,"api_calls":0,"images":0}
    all_articles = []
    all_ads = []

    if args.mode in ("full","news"):
        candidates = None
        if args.stage == "process":
            candidates = input_data if isinstance(input_data, list) else input_data.get("articles")
            
        r, arts = run_news_pipeline(cfg, wp, args.dry_run, args.stage, candidates)
        all_articles.extend(arts)
        for k in r: total[k] = total.get(k,0) + r[k]

    if args.mode in ("full","ads"):
        candidates = None
        if args.stage == "process":
            # If input is a list, we need to distinguish between ads and articles if mixed?
            # For simplicity, if it's a list, we assume it matches the mode or contains what we need.
            # But usually the UI sends just the selected items.
            # If the list contains items with "source" that implies ad source, maybe?
            # Or we just pass the same list and let the pipeline filter?
            # run_ads_pipeline doesn't filter by source type strictly if passed explicitly?
            # Let's assume input_data list is correct for the mode.
            candidates = input_data if isinstance(input_data, list) else input_data.get("ads")
            
        r, ads = run_ads_pipeline(cfg, wp, args.dry_run, args.stage, candidates)
        all_ads.extend(ads)
        for k in r: total[k] = total.get(k,0) + r[k]

    # Save results
    output_data = {
        "articles": all_articles, 
        "ads": all_ads, 
        "stats": total, 
        "timestamp": datetime.now().isoformat(),
        "mode": args.mode,
        "dry_run": args.dry_run
    }
    
    # Save to --output if specified
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(output_data, f, indent=2, default=str)
            logger.info(f"Saved output to {args.output}")
        except Exception as e:
            logger.error(f"Failed to save output: {e}")

    # Always update latest_results.json for dashboard
    results_file = LOG_DIR / "latest_results.json"
    try:
        with open(results_file, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2, default=str)
    except Exception as e:
        logger.error(f"Failed to save results json: {e}")

    elapsed = datetime.now() - start
    logger.info("\n" + "=" * 60)
    logger.info("  PIPELINE COMPLETE")
    logger.info("=" * 60)
    logger.info("=" * 60)
    logger.info(f"  Mode           : {args.mode.upper()}{' (DRY RUN)' if args.dry_run else ''}")
    logger.info(f"  Articles found : {total['articles_found']}")
    logger.info(f"  Articles posted: {total['articles_posted']}")
    logger.info(f"  Dupes skipped  : {total['articles_skipped']}")
    logger.info(f"  Featured images: {total['images']}")
    logger.info(f"  Ads found      : {total['ads_found']}")
    logger.info(f"  Ads posted     : {total['ads_posted']}")
    logger.info(f"  Ads dupes skip : {total.get('ads_skipped', 0)}")
    logger.info(f"  API calls used : {total['api_calls']}")
    logger.info(f"  Time elapsed   : {elapsed.seconds}s")
    logger.info("=" * 60)
    if args.dry_run:
        logger.info("\n⚠️  DRY RUN — nothing was posted to WordPress.")

if __name__ == "__main__":
    main()
