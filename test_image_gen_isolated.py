
import os
import sys
import logging
from pathlib import Path

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent / "scripts"))

from config_loader import load_config
from image_generator import generate_image_gemini, generate_image_pollinations

logging.basicConfig(level=logging.INFO)

def test_gemini():
    cfg = load_config()
    api_key = cfg.get("gemini", {}).get("api_key")
    if not api_key:
        print("No Gemini API key found")
        return

    print(f"Testing Gemini with key: {api_key[:10]}...")
    try:
        img = generate_image_gemini(api_key, "A futuristic city in Kuwait with tall towers")
        if img:
            print(f"Success! Generated {len(img)} bytes")
            with open("test_gemini.jpg", "wb") as f:
                f.write(img)
        else:
            print("Failed to generate image with Gemini")
    except Exception as e:
        print(f"Error: {e}")

def test_pollinations():
    print("Testing Pollinations...")
    try:
        img = generate_image_pollinations("A futuristic city in Kuwait with tall towers")
        if img:
            print(f"Success! Generated {len(img)} bytes")
            with open("test_pollinations.jpg", "wb") as f:
                f.write(img)
        else:
            print("Failed to generate image with Pollinations")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_gemini()
    test_pollinations()
