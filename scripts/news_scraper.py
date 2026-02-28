"""
news_scraper.py
Fetches today's headlines from Kuwait and GCC news sources.
Returns a list of article dicts: {title, url, source, summary, published_date}
"""

import logging
import random
import time
from datetime import datetime, date
from typing import Optional
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# Rotate user agents to avoid bot detection
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
]

KUWAIT_SOURCES = [
    {
        "name": "Kuwait Times",
        "url": "https://kuwaittimes.com",
        "article_selector": ".article-title",
        "title_selector": "a",
        "summary_selector": "p, .excerpt",
    },
    {
        "name": "Arab Times",
        "url": "https://www.arabtimesonline.com",
        "article_selector": ".article-title",
        "title_selector": "a",
        "summary_selector": "p, .excerpt",
    },
    {
        "name": "Times of Kuwait",
        "url": "https://timeskuwait.com",
        "article_selector": "article, .post, h2 a, h3 a",
        "title_selector": "h1, h2, .entry-title",
        "summary_selector": "p, .excerpt",
    },
]

GCC_SOURCES = [
    {
        "name": "Gulf News",
        "url": "https://gulfnews.com/uae",
        "article_selector": "article, .article-item, h2 a, h3 a",
        "title_selector": "h1, h2, .article-title",
        "summary_selector": "p, .article-intro",
    },
    {
        "name": "Khaleej Times",
        "url": "https://www.khaleejtimes.com",
        "article_selector": "article, .story, h2 a, h3 a",
        "title_selector": "h1, h2, .headline",
        "summary_selector": "p, .intro",
    },
]

# Keywords that indicate expat-relevant content
EXPAT_KEYWORDS = [
    "expat", "expatriate", "resident", "residency", "visa", "iqama", "civil id",
    "traffic", "fine", "law", "regulation", "ministry", "electricity", "water",
    "school", "fee", "rent", "apartment", "job", "salary", "labour", "worker",
    "gulf", "kuwait", "gcc", "tax", "vat", "price", "fuel", "petrol",
    "hospital", "health", "medical", "ramadan", "holiday", "weekend",
    "driving", "license", "permit", "sponsor", "kafala", "nationality",
]


def get_headers() -> dict:
    # Use the known working User-Agent from test script
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    return {
        "User-Agent": ua,
    }


def score_article(title: str, summary: str = "") -> int:
    """Score an article 0-100 for expat relevance."""
    text = (title + " " + summary).lower()
    score = 0
    for kw in EXPAT_KEYWORDS:
        if kw in text:
            score += 10
    # Bonus for strong signals
    high_value = ["visa", "residency", "iqama", "traffic fine", "civil id", "new law", "regulation"]
    for kw in high_value:
        if kw in text:
            score += 15
    return min(score, 100)


def fetch_page(url: str, timeout: int = 15) -> Optional[BeautifulSoup]:
    """Fetch a URL and return a BeautifulSoup object, or None on failure."""
    try:
        resp = requests.get(url, headers=get_headers(), timeout=timeout)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        logger.info(f"  DEBUG: {url} - Status: {resp.status_code}, Len: {len(resp.text)}, Title: {soup.title.string.strip() if soup.title else 'No title'}")
        logger.info(f"  DEBUG: First 200 chars: {resp.text[:200]!r}")
        return soup
    except requests.exceptions.SSLError:
        try:
            resp = requests.get(url, headers=get_headers(), timeout=timeout, verify=False)
            return BeautifulSoup(resp.text, "lxml")
        except Exception as e:
            logger.warning(f"Failed to fetch {url}: {e}")
            return None
    except Exception as e:
        logger.warning(f"Failed to fetch {url}: {e}")
        return None


def extract_articles_from_source(source: dict, max_articles: int = 10) -> list[dict]:
    """Scrape article links and titles from a news source homepage."""
    logger.info(f"Fetching {source['name']}...")
    soup = fetch_page(source["url"])
    if not soup:
        logger.warning(f"Could not reach {source['name']}, skipping.")
        return []

    articles = []
    seen_urls = set()

    candidates = soup.select(source["article_selector"])
    logger.info(f"  DEBUG: Found {len(candidates)} candidates with selector '{source['article_selector']}'")
    
    if len(candidates) == 0:
         logger.debug(f"  DEBUG: HTML content length: {len(str(soup))}")

    # Try to find article links using multiple strategies
    for tag in candidates:
        # Get the link
        link = tag if tag.name == "a" else tag.find("a")
        if not link:
            continue
        href = link.get("href", "")
        if not href or href in seen_urls:
            continue

        # Make absolute URL
        if href.startswith("/"):
            base = source["url"].rstrip("/")
            href = base + href
        elif not href.startswith("http"):
            continue

        seen_urls.add(href)

        # Get title
        title_selector = source["title_selector"]
        title_el = tag.select_one(title_selector)
        
        title = ""
        if title_el:
            title = title_el.get_text(strip=True)
        elif link.get_text(strip=True):
            title = link.get_text(strip=True)

        if not title or len(title) < 10:
            continue

        # Get summary
        summary_selector = source.get("summary_selector", "p")
        summary_el = tag.select_one(summary_selector)
        summary = summary_el.get_text(strip=True)[:300] if summary_el else ""

        score = score_article(title, summary)

        articles.append({
            "title": title,
            "url": href,
            "source": source["name"],
            "summary": summary,
            "score": score,
            "published_date": date.today().isoformat(),
        })

        if len(articles) >= max_articles:
            break

    logger.info(f"  → Found {len(articles)} articles from {source['name']}")
    time.sleep(random.uniform(0.8, 1.5))  # polite delay
    return articles


def scrape_kuwait_news(max_per_source: int = 8) -> list[dict]:
    """Scrape all Kuwait news sources."""
    logger.info("=== Scraping Kuwait News Sources ===")
    all_articles = []
    for source in KUWAIT_SOURCES:
        articles = extract_articles_from_source(source, max_per_source)
        all_articles.extend(articles)
    logger.info(f"Kuwait sources total: {len(all_articles)} articles")
    return all_articles


def scrape_gcc_news(max_per_source: int = 6) -> list[dict]:
    """Scrape all GCC news sources."""
    logger.info("=== Scraping GCC News Sources ===")
    all_articles = []
    for source in GCC_SOURCES:
        articles = extract_articles_from_source(source, max_per_source)
        all_articles.extend(articles)
    logger.info(f"GCC sources total: {len(all_articles)} articles")
    return all_articles


def select_top_articles(articles: list[dict], n: int = 3) -> list[dict]:
    """Sort by expat relevance score and return top N."""
    sorted_articles = sorted(articles, key=lambda a: a["score"], reverse=True)
    top = sorted_articles[:n]
    logger.info(f"Selected top {len(top)} articles by expat relevance score:")
    for a in top:
        logger.info(f"  [{a['score']:3d}] {a['title'][:70]}  ({a['source']})")
    return top
