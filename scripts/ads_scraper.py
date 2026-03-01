"""
ads_scraper.py
Scrapes classified ads from Kuwait listings sites.
Returns a list of ad dicts: {title, description, price, phone, category, source_url}
"""

import logging
import random
import re
import time
from difflib import SequenceMatcher
from typing import Optional
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
]

# Ad sources with their selectors
AD_SOURCES = [
    {
        "name": "Indians in Kuwait",
        "url": "https://www.indiansinkuwait.com/classifieds",
        "listing_selector": "article, .classified-item, .listing, .ad-item, tr, .row",
        "title_selector": "a, h2, h3, .title",
        "price_selector": ".price, .amount",
        "link_selector": "a",
    },
]

# Category mapping by keywords in title
CATEGORY_MAP = {
    "apartment": "Accommodation",
    "flat": "Accommodation",
    "room": "Accommodation",
    "villa": "Accommodation",
    "house": "Accommodation",
    "bhk": "Accommodation",
    "furnished": "Accommodation",
    "teacher": "Jobs",
    "job": "Jobs",
    "wanted": "Jobs",
    "hiring": "Jobs",
    "vacancy": "Jobs",
    "driver": "Jobs",
    "nurse": "Jobs",
    "engineer": "Jobs",
    "toyota": "Cars",
    "honda": "Cars",
    "nissan": "Cars",
    "bmw": "Cars",
    "mercedes": "Cars",
    "car": "Cars",
    "suv": "Cars",
    "iphone": "Electronics",
    "samsung": "Electronics",
    "laptop": "Electronics",
    "mobile": "Electronics",
    "phone": "Electronics",
    "tv": "Electronics",
    "translation": "Services",
    "typing": "Services",
    "cleaning": "Services",
    "repair": "Services",
    "delivery": "Services",
    "tutoring": "Services",
}


def get_headers() -> dict:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive",
    }


def categorize_ad(title: str) -> str:
    title_lower = title.lower()
    for keyword, category in CATEGORY_MAP.items():
        if keyword in title_lower:
            return category
    return "General"


def extract_phone(text: str) -> str:
    """Extract phone numbers from text — preserved verbatim."""
    patterns = [
        r'\+965[\s\-]?\d{4}[\s\-]?\d{4}',
        r'00965[\s\-]?\d{4}[\s\-]?\d{4}',
        r'\b9\d{7}\b',   # Kuwait mobile: 9xxxxxxx
        r'\b6\d{7}\b',   # Kuwait mobile: 6xxxxxxx
        r'\b2\d{7}\b',   # Kuwait landline: 2xxxxxxx
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0).strip()
    return ""


def fetch_page(url: str, timeout: int = 20) -> Optional[BeautifulSoup]:
    try:
        resp = requests.get(url, headers=get_headers(), timeout=timeout)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "lxml")
    except requests.exceptions.SSLError:
        try:
            resp = requests.get(url, headers=get_headers(), timeout=timeout, verify=False)
            return BeautifulSoup(resp.text, "lxml")
        except Exception as e:
            logger.warning(f"SSL error fetching {url}: {e}")
            return None
    except Exception as e:
        logger.warning(f"Failed to fetch {url}: {e}")
        return None


def fetch_ad_detail(url: str) -> dict:
    """Fetch a single ad detail page to extract phone and full description."""
    soup = fetch_page(url)
    if not soup:
        return {"description": "", "phone": ""}

    # Try to extract full description
    desc = ""
    for selector in [".description", ".details", ".ad-description", "article p", ".post-content"]:
        el = soup.select_one(selector)
        if el:
            desc = el.get_text(separator=" ", strip=True)[:500]
            break
    if not desc:
        # fallback: grab all paragraph text
        paras = soup.find_all("p")
        desc = " ".join(p.get_text(strip=True) for p in paras[:3])[:500]

    # Try to extract phone
    full_text = soup.get_text()
    phone = extract_phone(full_text)

    return {"description": desc, "phone": phone}


def parse_json_ld_ads(soup: BeautifulSoup, source: dict, max_ads: int) -> list[dict]:
    import json
    ads = []
    scripts = soup.find_all("script", type="application/ld+json")
    
    logger.debug(f"Found {len(scripts)} JSON-LD scripts")

    for s in scripts:
        try:
            content = s.string
            if not content: continue
            
            data = json.loads(content)
            items_list = []
            
            # Case 1: Root is ItemList
            if data.get("@type") == "ItemList":
                items_list = data.get("itemListElement", [])
            
            # Case 2: ItemList is in @graph
            elif "@graph" in data:
                for graph_item in data["@graph"]:
                    if graph_item.get("@type") == "ItemList":
                        items_list = graph_item.get("itemListElement", [])
                        break
            
            # Case 3: Just a list of items?
            elif isinstance(data, list):
                # Sometimes it's a list of objects
                items_list = data

            if items_list:
                logger.debug(f"Found {len(items_list)} items in JSON-LD")
                for item_wrapper in items_list:
                    # item_wrapper might be the item itself or contain "item"
                    item = item_wrapper.get("item", item_wrapper)
                    
                    # Handle if item is just a string (URL) - skip
                    if isinstance(item, str): continue
                    
                    title = item.get("name", "")
                    url = item.get("url", "")
                    
                    if not title or not url:
                        continue
                        
                    price = "0 KWD"
                    offers = item.get("offers", {})
                    if isinstance(offers, dict):
                         p_val = offers.get("price", "0")
                         curr = offers.get("priceCurrency", "KWD")
                         price = f"{p_val} {curr}"
                         
                    category = categorize_ad(title)
                    desc = item.get("description", "")
                    phone = extract_phone(desc)
                    
                    ads.append({
                        "title": title,
                        "url": url,
                        "price": price,
                        "phone": phone,
                        "category": category,
                        "source": source["name"],
                        "description": desc,
                    })
                    
                    if len(ads) >= max_ads:
                        return ads
        except Exception as e:
            logger.debug(f"JSON-LD parsing error: {e}")
            continue
            
    return ads


def scrape_source(source: dict, max_ads: int = 10) -> list[dict]:
    """Scrape ads from a single source."""
    logger.info(f"Scraping {source['name']}...")
    soup = fetch_page(source["url"])
    if not soup:
        logger.warning(f"Could not reach {source['name']}, skipping.")
        return []

    if source.get("json_ld"):
        logger.info(f"  Using JSON-LD parsing for {source['name']}")
        ads = parse_json_ld_ads(soup, source, max_ads)
        logger.info(f"  → Found {len(ads)} ads from {source['name']}")
        return ads

    ads = []
    seen_urls = set()

    for item in soup.select(source["listing_selector"]):
        # Title
        title_el = item.select_one(source["title_selector"])
        title = title_el.get_text(strip=True) if title_el else ""
        if not title or len(title) < 5:
            continue

        # Link
        link_el = item.select_one("a")
        href = ""
        if link_el:
            href = link_el.get("href", "")
            if href.startswith("/"):
                base = source["url"].split("/")[0] + "//" + source["url"].split("/")[2]
                href = base + href

        if href in seen_urls:
            continue
        seen_urls.add(href)

        # Price
        price_el = item.select_one(source["price_selector"])
        price = price_el.get_text(strip=True) if price_el else ""
        # Normalize price
        if price and not any(c.isdigit() for c in price):
            price = ""

        category = categorize_ad(title)
        phone = extract_phone(item.get_text())

        ads.append({
            "title": title,
            "url": href,
            "price": price,
            "phone": phone,
            "category": category,
            "source": source["name"],
            "description": "",  # filled in fetch_details step
        })

        if len(ads) >= max_ads:
            break

    logger.info(f"  → Found {len(ads)} ads from {source['name']}")
    time.sleep(random.uniform(1.0, 2.0))
    return ads


def fetch_ad_details(ads: list[dict], max_ads: int = 5) -> list[dict]:
    """Fetch detail pages for top N ads to get phone numbers and full descriptions."""
    enriched = []
    for i, ad in enumerate(ads[:max_ads]):
        logger.info(f"Fetching detail page {i+1}/{min(len(ads), max_ads)}: {ad['title'][:50]}...")
        if ad.get("url"):
            detail = fetch_ad_detail(ad["url"])
            if detail["description"]:
                ad["description"] = detail["description"]
            if detail["phone"] and not ad["phone"]:
                ad["phone"] = detail["phone"]
        enriched.append(ad)
        time.sleep(random.uniform(0.5, 1.2))
    return enriched


def scrape_all_ads(max_per_source: int = 8, max_total: int = 5) -> list[dict]:
    """Scrape all ad sources and return up to max_total ads."""
    all_ads = []
    for source in AD_SOURCES:
        ads = scrape_source(source, max_per_source)
        all_ads.extend(ads)

    # Deduplicate by title similarity (SequenceMatcher at 0.70 threshold)
    unique = []
    seen_titles = []
    for ad in all_ads:
        title_lower = ad["title"].lower()
        is_dupe = False
        for t in seen_titles:
            if SequenceMatcher(None, title_lower, t).ratio() >= 0.70:
                is_dupe = True
                logger.info(f"  Ad dedup: skipping '{ad['title'][:50]}' (similar to existing)")
                break
        if not is_dupe:
            unique.append(ad)
            seen_titles.append(title_lower)

    # Cap at max_total
    result = unique[:max_total]
    logger.info(f"Total ads collected: {len(result)} (capped at {max_total})")
    return result
