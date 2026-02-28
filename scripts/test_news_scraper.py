
import logging
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "scripts"))
from bs4 import BeautifulSoup
import requests
from news_scraper import KUWAIT_SOURCES

# Setup logging
logging.basicConfig(level=logging.DEBUG, stream=sys.stdout)
logger = logging.getLogger("scripts.news_scraper")
logger.setLevel(logging.DEBUG)

def test_news():
    for source in KUWAIT_SOURCES:
        print(f"\n--- Testing {source['name']} ---")
        print(f"URL: {source['url']}")
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        }
        try:
            resp = requests.get(source['url'], headers=headers, timeout=15)
            print(f"Status: {resp.status_code}")
            if resp.status_code != 200:
                print("Skipping due to status code")
                continue
                
            soup = BeautifulSoup(resp.text, "lxml")
            
            # Test selectors
            articles = soup.select(source["article_selector"])
            print(f"Found {len(articles)} article candidates with selector '{source['article_selector']}'")
            
            valid_count = 0
            for i, tag in enumerate(articles[:5]):
                print(f"\nArticle {i}:")
                # Link
                link = tag if tag.name == "a" else tag.find("a")
                if not link:
                    print("  No link found")
                    continue
                href = link.get("href", "")
                print(f"  Link: {href}")
                
                # Title
                title_selector = source["title_selector"]
                title_el = tag.select_one(title_selector)
                title = ""
                if title_el:
                    title = title_el.get_text(strip=True)
                    print(f"  Title (from selector): {title}")
                elif link.get_text(strip=True):
                    title = link.get_text(strip=True)
                    print(f"  Title (from link): {title}")
                else:
                    print("  No title found")
                    
                if title and len(title) >= 10:
                    valid_count += 1
            
            print(f"\nTotal potentially valid articles in sample: {valid_count}")
            
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    test_news()
