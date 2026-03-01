"""
image_generator.py — generates featured images using Gemini Imagen 3,
uploads to WordPress, sets as featured image.
Fallback: Pexels free stock photos.
"""
import logging
import requests
import io
import time
from PIL import Image

logger = logging.getLogger(__name__)


def optimize_image(image_bytes: bytes, max_width: int = 800, quality: int = 70) -> bytes:
    """Resize and compress image for web (Low Res)."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        
        # Convert to RGB if RGBA (Pexels/Gemini are usually RGB, but safe to check)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
            
        # Resize if larger than max_width
        if img.width > max_width:
            ratio = max_width / img.width
            new_height = int(img.height * ratio)
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
            
        # Save to bytes
        output = io.BytesIO()
        img.save(output, format="JPEG", quality=quality, optimize=True)
        optimized_bytes = output.getvalue()
        
        logger.info(f"  → Image optimized: {len(image_bytes)//1024}KB -> {len(optimized_bytes)//1024}KB")
        return optimized_bytes
    except Exception as e:
        logger.warning(f"Image optimization failed: {e}. Using original.")
        return image_bytes


def generate_image_gemini(api_key: str, prompt: str) -> bytes | None:
    """Generate image using Gemini Imagen 3 via new google.genai SDK."""
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        
        # Try different models if one fails
        # Using newer models found in list_models()
        models_to_try = [
            "imagen-4.0-fast-generate-001",
            "imagen-4.0-generate-001",
            "imagen-3.0-generate-001", 
            "imagen-2",
        ]
        
        for model in models_to_try: 
            try:
                # For imagen-4.0, we might need to verify the call signature, 
                # but let's try the standard generate_images first.
                result = client.models.generate_images(
                    model=model,
                    prompt=prompt,
                    config={"number_of_images": 1, "aspect_ratio": "16:9", "person_generation": "DONT_ALLOW"},
                )
                if result.generated_images:
                    img_bytes = result.generated_images[0].image.image_bytes
                    logger.info(f"  → Gemini Imagen ({model}) image generated ({len(img_bytes)//1024}KB)")
                    return img_bytes
            except Exception as e:
                logger.warning(f"Gemini model {model} failed: {e}")
                continue
                
    except Exception as e:
        logger.warning(f"Gemini Imagen failed: {e}")
    return None


def generate_image_pollinations(prompt: str) -> bytes | None:
    """Generate image using Pollinations.ai (free, no key)."""
    try:
        # Clean prompt for URL
        import urllib.parse
        # Use more of the AI-generated prompt (200 chars instead of 100)
        encoded_prompt = urllib.parse.quote(f"editorial photo of {prompt[:200]}")
        # Use model 'flux' or 'turbo' which are often more reliable
        url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=800&height=450&model=flux&nologo=true"
        
        logger.info(f"  Attempting Pollinations.ai with prompt: {prompt[:50]}...")
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://pollinations.ai/",
        }
        
        resp = requests.get(url, headers=headers, timeout=30)
        if resp.status_code == 200:
            logger.info("  → Pollinations.ai image generated")
            return resp.content
        elif resp.status_code == 530:
             logger.warning("  Pollinations.ai returned 530 (Cloudflare/Policy). Skipping.")
        else:
            logger.warning(f"Pollinations.ai failed: {resp.status_code}")
    except Exception as e:
        logger.warning(f"Pollinations.ai failed: {e}")
    return None


def fetch_pexels_image(title: str, api_key: str = None) -> bytes | None:
    """Fetch a relevant free stock photo from Pexels with multi-query strategy."""
    if not api_key:
        logger.warning("No Pexels API key provided. Skipping.")
        return None

    stop = {"the","a","an","and","or","for","in","on","at","to","of","with","by","from",
            "is","are","was","were","its","this","that","new","has","have","been","will",
            "may","can","also","said","says","would","could","should","about","after",
            "before","during","between","under","over","into","through"}
    words = [w for w in title.lower().split() if w.isalpha() and len(w) > 2 and w not in stop]

    # Build search queries from specific to general
    search_queries = []
    if len(words) >= 3:
        search_queries.append(" ".join(words[:3]) + " Kuwait")
    if len(words) >= 2:
        search_queries.append(" ".join(words[:2]))
    if words:
        search_queries.append(words[0] + " Kuwait")
    search_queries.extend(["Kuwait city skyline", "Kuwait modern architecture"])

    try:
        for search_query in search_queries:
            resp = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": api_key},
                params={"query": search_query, "per_page": 1, "orientation": "landscape"},
                timeout=10
            )
            if resp.status_code == 401:
                logger.warning("Pexels API Unauthorized (Check Key)")
                return None

            photos = resp.json().get("photos", [])
            if photos:
                img_url = photos[0]["src"]["large"]
                img_resp = requests.get(img_url, timeout=30)
                img_resp.raise_for_status()
                logger.info(f"  → Pexels image fetched for '{search_query}'")
                return img_resp.content
    except Exception as e:
        logger.warning(f"Pexels fetch failed: {e}")
    return None



TOPIC_VISUAL_MAP = {
    "traffic": "modern highway with traffic signals and road signs, Kuwait cityscape background",
    "fine": "official government document with stamps on a wooden desk, close-up",
    "visa": "passport and travel documents arranged on a desk with a pen",
    "residency": "passport and official residency documents with stamps, close-up",
    "iqama": "stack of official ID cards and documents on a clean desk",
    "civil id": "identity card and official paperwork on a government counter",
    "rent": "modern apartment building exterior with balconies, Middle Eastern architecture",
    "housing": "residential apartment complex with landscaped courtyard, Gulf-style",
    "apartment": "modern apartment building exterior in a Gulf city neighborhood",
    "salary": "modern office workspace with laptop, coffee, and documents",
    "job": "professional office environment with desks and computers",
    "labour": "construction site with cranes and building framework, wide shot",
    "worker": "modern industrial workspace with safety equipment, no people",
    "hospital": "modern hospital building exterior with ambulance bay",
    "health": "medical equipment and stethoscope on a clean surface",
    "medical": "modern clinic interior with medical instruments, clean bright",
    "school": "school building exterior with playground and gates",
    "education": "classroom with desks, whiteboard, and books, bright lighting",
    "fuel": "modern gas station with fuel pumps, evening lighting",
    "petrol": "fuel pump nozzle close-up at a modern gas station",
    "electricity": "electrical power lines and transformer station at sunset",
    "water": "modern water treatment facility or water tower, aerial view",
    "ramadan": "lanterns and crescent moon decorations on a building facade at dusk",
    "holiday": "decorated street with festive lights in a modern Gulf city",
    "driving": "car dashboard view of a modern multi-lane highway",
    "license": "official document and car keys on a desk, top-down view",
    "tax": "financial documents, calculator, and laptop on an office desk",
    "vat": "shopping receipt and calculator on a store counter, close-up",
    "price": "supermarket shelves with price tags, wide-angle retail store",
    "law": "wooden gavel and legal books on a polished desk",
    "regulation": "official gazette document with government seal, close-up",
    "sponsor": "business handshake agreement documents on a conference table",
    "car": "parked sedan car on a clean street, modern Gulf city background",
    "property": "luxury residential tower with glass facade, Gulf skyline",
    "restaurant": "modern restaurant exterior with outdoor seating area",
    "mall": "modern shopping mall interior with escalators and bright lighting",
    "airport": "modern airport terminal interior with departure boards",
    "flight": "commercial airplane on a runway with terminal in background",
}

IMAGE_SAFETY_RULES = """Generate a descriptive image prompt for a news article. Rules:
- NO people, faces, or human body parts
- NO political figures, flags, or government symbols
- NO religious symbols, mosques, or churches
- NO military or police imagery
- NO text, logos, or watermarks
- Focus on: objects, infrastructure, documents, technology, vehicles, landscapes, cityscapes
- Style: professional editorial photography, bright natural lighting, 16:9 aspect ratio
- Must be relevant to the article topic"""


def generate_smart_prompt(article: dict, gemini_api_key: str = None) -> str:
    """Generate a topic-specific image prompt using AI with keyword fallback."""
    title = article.get("wp_title") or article.get("title", "")
    summary = article.get("summary", "")

    # Try AI-generated prompt first
    if gemini_api_key:
        try:
            from google import genai
            client = genai.Client(api_key=gemini_api_key)
            prompt_request = f"""{IMAGE_SAFETY_RULES}

Article title: {title}
Article summary: {summary[:200]}

Write a single image generation prompt (one paragraph, max 80 words) describing a scene that illustrates this article's topic. Be specific to the topic, not generic."""

            resp = client.models.generate_content(model="gemini-2.0-flash", contents=prompt_request)
            ai_prompt = resp.text.strip().strip('"').strip("'")
            if ai_prompt and len(ai_prompt) > 20:
                logger.info(f"  AI-generated image prompt: {ai_prompt[:80]}...")
                return ai_prompt
        except Exception as e:
            logger.warning(f"  AI prompt generation failed: {e}")

    # Fallback: topic-mapped template
    title_lower = title.lower()
    for keyword, visual in TOPIC_VISUAL_MAP.items():
        if keyword in title_lower:
            prompt = f"Professional editorial photo: {visual}. Bright natural lighting, photorealistic, no text, no people."
            logger.info(f"  Topic-mapped image prompt (keyword: '{keyword}'): {prompt[:80]}...")
            return prompt

    # Default fallback
    return (
        f"Professional news photograph illustrating: {title}. "
        f"Modern Kuwait cityscape, contemporary Gulf architecture, bright natural daylight, "
        f"wide establishing shot, photorealistic, no text overlays, no people."
    )


def build_prompt(article: dict) -> str:
    """Legacy wrapper — use generate_smart_prompt() for AI-powered prompts."""
    title = article.get("wp_title") or article.get("title", "")
    return (
        f"Professional news photograph illustrating: {title}. "
        f"Kuwait city, modern Gulf architecture, bright natural daylight, "
        f"wide establishing shot, photorealistic, no text overlays, no people."
    )


def upload_to_wordpress(wp_client, image_bytes: bytes, filename: str) -> int | None:
    try:
        resp = wp_client.session.post(
            f"{wp_client.api_url}/media",
            headers={"Content-Disposition": f'attachment; filename="{filename}"', "Content-Type": "image/jpeg"},
            data=image_bytes,
            timeout=60
        )
        if resp.status_code in (200, 201):
            media_id = resp.json()["id"]
            logger.info(f"  → Uploaded to WP Media Library: ID {media_id}")
            return media_id
        logger.warning(f"WP media upload failed: {resp.status_code}")
    except Exception as e:
        logger.warning(f"WP media upload error: {e}")
    return None


def set_featured_image(wp_client, post_id: int, media_id: int) -> bool:
    try:
        resp = wp_client.session.post(
            f"{wp_client.api_url}/posts/{post_id}",
            json={"featured_media": media_id},
            timeout=15
        )
        return resp.status_code in (200, 201)
    except Exception as e:
        logger.warning(f"Could not set featured image: {e}")
        return False


def generate_and_attach_image(article: dict, wp_client, gemini_api_key: str, pexels_api_key: str = None, dry_run: bool = False) -> dict:
    title = article.get("wp_title") or article.get("title", "")
    post_id = article.get("post_id")

    if dry_run:
        logger.info(f"  [DRY RUN] Would generate featured image for '{title}'")
        return article

    if not post_id:
        logger.warning(f"  Cannot attach image: No post_id for '{title}'")
        return article

    prompt = generate_smart_prompt(article, gemini_api_key=gemini_api_key)
    logger.info(f"  Generating image for '{title}'...")
    
    # 1. Try Gemini
    img_bytes = None
    if gemini_api_key:
        img_bytes = generate_image_gemini(gemini_api_key, prompt)
        
    # 2. Fallback to Pollinations.ai (Free, Reliable)
    if not img_bytes:
        logger.info("  Falling back to Pollinations.ai...")
        img_bytes = generate_image_pollinations(prompt)
        
    # 3. Fallback to Pexels (Last resort)
    if not img_bytes and pexels_api_key:
        logger.info("  Falling back to Pexels...")
        img_bytes = fetch_pexels_image(title, pexels_api_key)
        
    if not img_bytes:
        logger.warning("  No image generated or fetched.")
        return article
        
    # 4. Optimize (Low Res)
    img_bytes = optimize_image(img_bytes)
    
    # 4. Upload
    filename = f"featured-{int(time.time())}.jpg"
    media_id = upload_to_wordpress(wp_client, img_bytes, filename)
    
    if media_id:
        if set_featured_image(wp_client, post_id, media_id):
            logger.info("  ✓ Featured image set successfully")
            article["media_id"] = media_id
            
    return article
