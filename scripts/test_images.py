
import sys
import os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.resolve() / "scripts"))

from config_loader import load_config
from image_generator import generate_image_gemini, fetch_pexels_image, optimize_image, generate_image_pollinations

def test_image_generation():
    cfg = load_config()
    gemini_key = cfg.get("gemini", {}).get("api_key")
    
    print(f"Testing Gemini Image Gen with key: {gemini_key[:10]}...")
    prompt = "Kuwait city skyline, modern architecture, bright daylight, photorealistic"
    
    # 1. Test Gemini
    img = generate_image_gemini(gemini_key, prompt)
    if img:
        print(f"✅ Gemini Success: {len(img)//1024} KB")
        opt = optimize_image(img)
        print(f"   Optimized: {len(opt)//1024} KB")
    else:
        print("❌ Gemini Failed")
        
    # 2. Test Pollinations.ai Fallback
    print("\nTesting Pollinations.ai Fallback...")
    img = generate_image_pollinations(prompt)
    if img:
        print(f"✅ Pollinations Success: {len(img)//1024} KB")
        opt = optimize_image(img)
        print(f"   Optimized: {len(opt)//1024} KB")
    else:
        print("❌ Pollinations Failed")
        
    # 3. Test Pexels Fallback
    print("\nTesting Pexels Fallback...")
    img = fetch_pexels_image("Kuwait City")
    if img:
        print(f"✅ Pexels Success: {len(img)//1024} KB")
        opt = optimize_image(img)
        print(f"   Optimized: {len(opt)//1024} KB")
    else:
        print("❌ Pexels Failed")

if __name__ == "__main__":
    test_image_generation()
