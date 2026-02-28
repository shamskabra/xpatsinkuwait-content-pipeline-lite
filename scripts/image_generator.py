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
        # Use a simpler prompt for Pollinations to avoid safety filters
        encoded_prompt = urllib.parse.quote(f"editorial photo of {prompt[:100]}")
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
    """Fetch a relevant free stock photo from Pexels."""
    if not api_key:
        logger.warning("No Pexels API key provided. Skipping.")
        return None
        
    stop = {"the","a","an","and","or","for","in","on","at","to","of","with","by","from","is","are","was","were","its","this","that"}
    words = [w for w in title.lower().split() if w.isalpha() and w not in stop]
    query = " ".join(words[:4]) + " Kuwait"

    try:
        for search_query in [query, "Kuwait city skyline", "Kuwait modern architecture"]:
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



def build_prompt(article: dict) -> str:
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
        
    prompt = build_prompt(article)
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
