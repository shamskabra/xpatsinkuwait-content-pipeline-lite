
import logging
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "scripts"))
from bs4 import BeautifulSoup
import requests
from ads_scraper import parse_json_ld_ads, scrape_source, AD_SOURCES

# Setup logging
logging.basicConfig(level=logging.DEBUG, stream=sys.stdout)
logger = logging.getLogger("scripts.ads_scraper")
logger.setLevel(logging.DEBUG)

def test_opensooq():
    print("\n--- Testing OpenSooq ---")
    source = AD_SOURCES[0] # OpenSooq
    print(f"URL: {source['url']}")
    
    # Manually fetch to debug
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    }
    resp = requests.get(source['url'], headers=headers)
    print(f"Status: {resp.status_code}")
    soup = BeautifulSoup(resp.text, "lxml")
    
    # Test JSON-LD parsing
    import json
    scripts = soup.find_all("script", type="application/ld+json")
    print(f"Found {len(scripts)} JSON-LD scripts")
    for i, s in enumerate(scripts):
        try:
            data = json.loads(s.string)
            print(f"Script {i} Type: {data.get('@type')}")
            if i == 1:
                print(f"Script 1 keys: {data.keys()}")
                if "@graph" in data:
                    print("Script 1 has @graph. Types in graph:")
                    for item in data["@graph"]:
                        print(f"  - {item.get('@type')}")
            if data.get("@type") == "ItemList":
                print(f"  ItemList Element keys: {data.keys()}")
                if "itemListElement" in data:
                    print(f"  First item: {data['itemListElement'][0]}")
        except Exception as e:
            print(f"Script {i} Error: {e}")

    ads = parse_json_ld_ads(soup, source, 5)
    print(f"Found {len(ads)} ads via JSON-LD")

def test_4sale():
    print("\n--- Testing 4Sale ---")
    source = AD_SOURCES[1] # 4Sale
    print(f"URL: {source['url']}")
    
    resp = requests.get(source['url'], headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    })
    print(f"Status: {resp.status_code}")
    soup = BeautifulSoup(resp.text, "lxml")
    
    # Test CSS selectors
    items = soup.select(source["listing_selector"])
    print(f"Found {len(items)} items with selector '{source['listing_selector']}'")
    
    for i, item in enumerate(items[:3]):
        print(f"\nItem {i}:")
        # Title
        title_el = item.select_one(source["title_selector"])
        print(f"  Title El: {title_el}")
        if title_el:
            print(f"  Title: {title_el.get_text(strip=True)}")
            
        # Price
        price_el = item.select_one(source["price_selector"])
        print(f"  Price El: {price_el}")
        if price_el:
            print(f"  Price: {price_el.get_text(strip=True)}")
        
        # Link
        link_el = item.select_one(source["link_selector"])
        if link_el:
             print(f"  Link: {link_el.get('href')}")

if __name__ == "__main__":
    test_opensooq()
    test_4sale()
