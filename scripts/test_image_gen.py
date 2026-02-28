
import sys
import os
import logging
from pathlib import Path

# Setup paths
ROOT_DIR = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from config_loader import load_config
from image_generator import generate_image_gemini, generate_image_pollinations, fetch_pexels_image, optimize_image

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test_image_gen")

def test_image_generation():
    logger.info("Loading config...")
    cfg = load_config()
    gemini_key = cfg.get("gemini", {}).get("api_key")
    pexels_key = cfg.get("pexels", {}).get("api_key")
    
    logger.info(f"Gemini Key Present: {'Yes' if gemini_key else 'No'}")
    logger.info(f"Pexels Key Present: {'Yes' if pexels_key else 'No'}")
    
    prompt = "Modern Kuwait City skyline with blue sky and sea, photorealistic, no text"
    
    # Test Gemini
    if gemini_key:
        logger.info("\n--- Testing Gemini Image Gen ---")
        img = generate_image_gemini(gemini_key, prompt)
        if img:
            logger.info(f"Gemini Success! Image size: {len(img)} bytes")
            opt = optimize_image(img)
            logger.info(f"Optimized size: {len(opt)} bytes")
        else:
            logger.error("Gemini Failed")
    else:
        logger.info("\nSkipping Gemini (No Key)")

    # Test Pollinations
    logger.info("\n--- Testing Pollinations.ai ---")
    img = generate_image_pollinations(prompt)
    if img:
        logger.info(f"Pollinations Success! Image size: {len(img)} bytes")
        opt = optimize_image(img)
        logger.info(f"Optimized size: {len(opt)} bytes")
    else:
        logger.error("Pollinations Failed")

    # Test Pexels
    if pexels_key:
        logger.info("\n--- Testing Pexels ---")
        img = fetch_pexels_image("Kuwait City Skyline", pexels_key)
        if img:
            logger.info(f"Pexels Success! Image size: {len(img)} bytes")
            opt = optimize_image(img)
            logger.info(f"Optimized size: {len(opt)} bytes")
        else:
            logger.error("Pexels Failed")
    else:
        logger.info("\nSkipping Pexels (No Key)")

if __name__ == "__main__":
    test_image_generation()
