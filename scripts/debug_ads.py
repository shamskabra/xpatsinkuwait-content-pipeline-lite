
import requests
from bs4 import BeautifulSoup

def debug_opensooq():
    url = "https://kuwait.opensooq.com/en/cars"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        print(f"OpenSooq Status: {resp.status_code}")
        soup = BeautifulSoup(resp.text, "html.parser")
        
        # Check common selectors
        selectors = [".listing-item", ".post-item", "article", ".ad-item", ".mb-32", ".PostItem"]
        for sel in selectors:
            count = len(soup.select(sel))
            print(f"Selector '{sel}': {count} matches")
            
        # Check for JSON-LD
        import json
        scripts = soup.find_all("script", type="application/ld+json")
        print(f"Found {len(scripts)} JSON-LD scripts.")
        for i, s in enumerate(scripts):
            try:
                data = json.loads(s.string)
                print(f"Script {i} type: {data.get('@type')}")
                if "@graph" in data:
                     print("  Has @graph")
            except Exception as e:
                print(f"Script {i} JSON decode error: {e}")
                print(f"Script {i} content start: {s.string[:100] if s.string else 'None'}")

        # Search for price indicators
        prices = soup.find_all(string=lambda t: t and ("KWD" in t or "KD" in t))
        print(f"Found {len(prices)} elements with 'KWD' or 'KD'")
        if prices:
            print(f"First price parent: {prices[0].parent}")
            print(f"Parent classes: {prices[0].parent.get('class')}")


        # Check for NEXT_DATA
        next_data = soup.find("script", id="__NEXT_DATA__")
        if next_data:
            print("Found __NEXT_DATA__ script!")
            try:
                data = json.loads(next_data.string)
                print("Keys in props:", data.get("props", {}).keys())
                page_props = data.get("props", {}).get("pageProps", {})
                print("Keys in pageProps:", page_props.keys())
                # Try to find listings in pageProps
                if "listings" in page_props:
                    print(f"Found {len(page_props['listings'])} listings in pageProps['listings']")
                elif "initialState" in page_props:
                     print("Found initialState in pageProps")
            except Exception as e:
                print(f"Error parsing NEXT_DATA: {e}")
        else:
            print("No __NEXT_DATA__ script found.")

    except Exception as e:
        print(f"OpenSooq Error: {e}")

def debug_4sale():
    url = "https://www.q84sale.com/en"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        print(f"\n4Sale Status: {resp.status_code}")
        soup = BeautifulSoup(resp.text, "html.parser")
        
        articles = soup.select("article")
        print(f"Found {len(articles)} articles.")
        if articles:
            first = articles[0]
            print("First article Text content:")
            print(first.get_text(separator=" | ", strip=True))
            
            # Dump all classes in first article
            print("Classes in first article:")
            tags = first.find_all(True)
            classes = set()
            for t in tags:
                if t.get("class"):
                    classes.update(t.get("class"))
            print(classes)
            
            # Check for link
            a = first.find("a")
            if a:
                 print(f"Found link: {a.get('href')}")
                
    except Exception as e:
        print(f"4Sale Error: {e}")

if __name__ == "__main__":
    debug_opensooq()
    debug_4sale()
