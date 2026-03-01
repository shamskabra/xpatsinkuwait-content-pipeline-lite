"""
rewriter.py — rewrites articles and ads using Google Gemini Flash (new google.genai SDK)
"""
import logging
import time
from google import genai
from google.genai import types
try:
    import anthropic
except ImportError:
    anthropic = None

logger = logging.getLogger(__name__)

def get_client(api_key: str):
    return genai.Client(api_key=api_key)

def get_anthropic_client(api_key: str):
    if not anthropic:
        logger.error("Anthropic library not installed. Run: pip install anthropic")
        return None
    return anthropic.Anthropic(api_key=api_key)

MODEL = "gemini-1.5-flash"
CLAUDE_MODEL = "claude-3-haiku-20240307"

NEWS_PROMPT = """You are a content writer for xpatsinkuwait.com, a site for English-speaking expats in Kuwait 
(Indians, Filipinos, Egyptians, Western expats). Write clear accessible English. Keep all facts accurate.
Always end with a "What This Means for Expats" paragraph. 300-500 words. 
Output only the article body — no headline, no markdown, no preamble."""

def parse_seo_fields(text: str):
    """Parse HEADLINE:, META:, and KEYPHRASE: lines from AI response."""
    headline = ""
    meta = ""
    keyphrase = ""
    content_lines = []
    for line in text.splitlines():
        if line.strip().startswith("HEADLINE:"):
            headline = line.split("HEADLINE:", 1)[1].strip().strip('"').strip("'")
        elif line.strip().startswith("META:"):
            meta = line.split("META:", 1)[1].strip().strip('"').strip("'")
        elif line.strip().startswith("KEYPHRASE:"):
            keyphrase = line.split("KEYPHRASE:", 1)[1].strip().strip('"').strip("'")
        else:
            content_lines.append(line)
    content = "\n".join(content_lines).strip()
    return content, headline, meta, keyphrase


def rewrite_article(client, article: dict, retries: int = 3) -> dict:
    title = article["title"]
    summary = article.get("summary", "")
    source = article.get("source", "")
    prompt = f"""{NEWS_PROMPT}

Headline: {title}
Source: {source}
Summary: {summary}

Write 300-500 words. End with "What This Means for Expats" paragraph.

After the article body, provide these on separate lines:
HEADLINE: [SEO headline, max 12 words]
META: [meta description, 150-160 characters, summarizing the article for search engines]
KEYPHRASE: [focus keyphrase, 2-4 words]"""

    logger.info(f"Rewriting: {title[:65]}...")
    for attempt in range(retries):
        try:
            resp = client.models.generate_content(model=MODEL, contents=prompt)
            text = resp.text.strip()
            content, wp_title, meta_desc, keyphrase = parse_seo_fields(text)
            if not wp_title:
                # Fallback: separate API call for headline
                time.sleep(2)
                title_resp = client.models.generate_content(
                    model=MODEL,
                    contents=f"Write a clear SEO headline for this Kuwait expat article. "
                             f"Original: '{title}'. Reply with ONLY the headline, no quotes, max 12 words."
                )
                wp_title = title_resp.text.strip().strip('"').strip("'")
            logger.info(f"  → {len(content.split())} words written")
            article["content"] = content
            article["wp_title"] = wp_title
            article["meta_description"] = meta_desc
            article["focus_keyphrase"] = keyphrase
            return article

        except Exception as e:
            err = str(e)
            if "429" in err or "quota" in err.lower() or "rate" in err.lower():
                wait = 20 + (attempt * 15)
                logger.warning(f"  Rate limit hit. Waiting {wait}s before retry {attempt+1}/{retries}...")
                time.sleep(wait)
            else:
                logger.error(f"Failed to rewrite '{title}': {e}")
                break

    # Fallback if API fails
    logger.warning(f"Using fallback content for '{title}' due to API failure")
    article["content"] = f"<p><strong>[Note: Rewrite failed due to API limits. Using original summary.]</strong></p><p>{summary}</p>"
    article["wp_title"] = title
    article["meta_description"] = ""
    article["focus_keyphrase"] = ""
    return article


def rewrite_article_anthropic(client, article: dict, retries: int = 3) -> dict:
    title = article["title"]
    summary = article.get("summary", "")
    source = article.get("source", "")

    prompt = f"""{NEWS_PROMPT}

Headline: {title}
Source: {source}
Summary: {summary}

Write 300-500 words. End with "What This Means for Expats" paragraph.

After the article body, provide these on separate lines:
HEADLINE: [SEO headline, max 12 words]
META: [meta description, 150-160 characters, summarizing the article for search engines]
KEYPHRASE: [focus keyphrase, 2-4 words]"""

    logger.info(f"Rewriting (Claude): {title[:65]}...")
    for attempt in range(retries):
        try:
            message = client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=1200,
                temperature=0.7,
                messages=[{"role": "user", "content": prompt}]
            )
            text = message.content[0].text.strip()
            content, wp_title, meta_desc, keyphrase = parse_seo_fields(text)
            if not wp_title:
                wp_title = title

            logger.info(f"  → {len(content.split())} words written (Claude)")
            article["content"] = content
            article["wp_title"] = wp_title
            article["meta_description"] = meta_desc
            article["focus_keyphrase"] = keyphrase
            return article

        except Exception as e:
            err = str(e)
            if "429" in err or "rate_limit" in err.lower():
                wait = 10 + (attempt * 5)
                logger.warning(f"  Rate limit hit. Waiting {wait}s...")
                time.sleep(wait)
            else:
                logger.error(f"Claude failed to rewrite '{title}': {e}")
                break

    # Fallback to original
    logger.warning(f"Using fallback content for '{title}' due to API failure")
    article["content"] = f"<p><strong>[Note: Rewrite failed. Using original summary.]</strong></p><p>{summary}</p>"
    article["wp_title"] = title
    article["meta_description"] = ""
    article["focus_keyphrase"] = ""
    return article



ADS_PROMPT = """Rewrite this Kuwait classified ad for xpatsinkuwait.com.
Keep prices EXACTLY as-is. Keep phone numbers EXACTLY as-is. Make copy appealing. 2-3 sentences.
Reply ONLY in this format:
TITLE: [max 10 words]
DESCRIPTION: [2-3 sentences]
META: [meta description, 150-160 characters, for search engines]
KEYPHRASE: [focus keyphrase, 2-4 words]"""

def rewrite_ad(client, ad: dict, retries: int = 3) -> dict:
    title = ad["title"]
    prompt = f"""{ADS_PROMPT}

Category: {ad.get('category','')}
Title: {title}
Description: {ad.get('description','')}
Price: {ad.get('price','')}
Contact: {ad.get('phone','')}"""

    logger.info(f"Rewriting ad: {title[:50]}...")
    for attempt in range(retries):
        try:
            resp = client.models.generate_content(model=MODEL, contents=prompt)
            text = resp.text.strip()
            rewritten_title = title
            rewritten_desc = ad.get("description", "")
            meta_desc = ""
            keyphrase = ""
            for line in text.splitlines():
                if line.startswith("TITLE:"):
                    rewritten_title = line.replace("TITLE:", "").strip()
                elif line.startswith("DESCRIPTION:"):
                    rewritten_desc = line.replace("DESCRIPTION:", "").strip()
                elif line.startswith("META:"):
                    meta_desc = line.replace("META:", "").strip().strip('"').strip("'")
                elif line.startswith("KEYPHRASE:"):
                    keyphrase = line.replace("KEYPHRASE:", "").strip().strip('"').strip("'")
            if ad.get("price") and ad["price"] not in rewritten_desc:
                rewritten_desc += f" Price: {ad['price']}."
            if ad.get("phone") and ad["phone"] not in rewritten_desc:
                rewritten_desc += f" Contact: {ad['phone']}."
            ad["rewritten_title"] = rewritten_title
            ad["rewritten_description"] = rewritten_desc
            ad["meta_description"] = meta_desc
            ad["focus_keyphrase"] = keyphrase
            return ad

        except Exception as e:
            err = str(e)
            if "429" in err or "quota" in err.lower():
                wait = 20 + (attempt * 15)
                logger.warning(f"  Rate limit hit. Waiting {wait}s before retry {attempt+1}/{retries}...")
                time.sleep(wait)
            else:
                logger.error(f"Failed to rewrite ad '{title}': {e}")
                break

    ad["rewritten_title"] = title
    ad["rewritten_description"] = ad.get("description", "")
    ad["meta_description"] = ""
    ad["focus_keyphrase"] = ""
    return ad


def rewrite_ad_anthropic(client, ad: dict, retries: int = 3) -> dict:
    title = ad["title"]
    prompt = f"""{ADS_PROMPT}

Category: {ad.get('category','')}
Title: {title}
Description: {ad.get('description','')}
Price: {ad.get('price','')}
Contact: {ad.get('phone','')}"""

    logger.info(f"Rewriting ad (Claude): {title[:50]}...")
    for attempt in range(retries):
        try:
            message = client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=300,
                temperature=0.5,
                messages=[{"role": "user", "content": prompt}]
            )
            text = message.content[0].text.strip()

            rewritten_title = title
            rewritten_desc = ad.get("description", "")
            meta_desc = ""
            keyphrase = ""
            for line in text.splitlines():
                if line.startswith("TITLE:"):
                    rewritten_title = line.replace("TITLE:", "").strip()
                elif line.startswith("DESCRIPTION:"):
                    rewritten_desc = line.replace("DESCRIPTION:", "").strip()
                elif line.startswith("META:"):
                    meta_desc = line.replace("META:", "").strip().strip('"').strip("'")
                elif line.startswith("KEYPHRASE:"):
                    keyphrase = line.replace("KEYPHRASE:", "").strip().strip('"').strip("'")
            if ad.get("price") and ad["price"] not in rewritten_desc:
                rewritten_desc += f" Price: {ad['price']}."
            if ad.get("phone") and ad["phone"] not in rewritten_desc:
                rewritten_desc += f" Contact: {ad['phone']}."

            ad["rewritten_title"] = rewritten_title
            ad["rewritten_description"] = rewritten_desc
            ad["meta_description"] = meta_desc
            ad["focus_keyphrase"] = keyphrase
            return ad

        except Exception as e:
            logger.error(f"Claude failed to rewrite ad: {e}")
            break

    ad["rewritten_title"] = title
    ad["rewritten_description"] = ad.get("description", "")
    ad["meta_description"] = ""
    ad["focus_keyphrase"] = ""
    return ad


def rewrite_all_articles(api_key: str, articles: list, min_words=300, max_words=500, anthropic_key: str = None) -> list:
    client = None
    using_claude = False
    
    if anthropic_key and anthropic:
        client = get_anthropic_client(anthropic_key)
        if client:
            using_claude = True
            logger.info("Using Anthropic Claude for rewriting...")
    
    if not client:
        if not api_key:
            logger.error("No API keys provided for rewriting!")
            return []
        client = get_client(api_key)
        logger.info("Using Gemini Flash for rewriting...")

    results = []
    for article in articles:
        if using_claude:
            article = rewrite_article_anthropic(client, article)
        else:
            article = rewrite_article(client, article)
            
        if article.get("content"):
            results.append(article)
        
        # Rate limit handling
        if using_claude:
            time.sleep(2) # Claude is generally faster/higher limits
        else:
            time.sleep(10)  # stay well within free tier: 15 req/min
            
    logger.info(f"Rewriting complete: {len(results)}/{len(articles)} articles")
    return results


def rewrite_all_ads(api_key: str, ads: list, anthropic_key: str = None) -> list:
    client = None
    using_claude = False
    
    if anthropic_key and anthropic:
        client = get_anthropic_client(anthropic_key)
        if client:
            using_claude = True
    
    if not client:
        if not api_key:
            return []
        client = get_client(api_key)

    results = []
    for ad in ads:
        if using_claude:
            ad = rewrite_ad_anthropic(client, ad)
        else:
            ad = rewrite_ad(client, ad)
        results.append(ad)
        
        if using_claude:
            time.sleep(1)
        else:
            time.sleep(5)
            
    logger.info(f"Ad rewriting complete: {len(results)} ads")
    return results