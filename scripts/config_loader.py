"""
config_loader.py — loads and validates references/config.json
"""
import json, sys
from pathlib import Path

ROOT_DIR = Path(__file__).parent.parent.resolve()
CONFIG_PATH = ROOT_DIR / "references" / "config.json"

def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print(f"\n❌  Config not found: {CONFIG_PATH}")
        print(f"   Copy references\\config.example.json → references\\config.json and fill it in.\n")
        sys.exit(1)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
    except json.JSONDecodeError as e:
        print(f"❌  config.json has invalid JSON: {e}")
        sys.exit(1)

    required = [("wordpress","url"),("wordpress","username"),("wordpress","app_password")]
    missing = []
    for section, key in required:
        val = cfg.get(section, {}).get(key, "")
        if not val or "..." in val:
            missing.append(f"  {section}.{key}")
            
    # Check for at least one AI provider
    gemini_key = cfg.get("gemini", {}).get("api_key", "")
    anthropic_key = cfg.get("anthropic", {}).get("api_key", "")
    
    if not gemini_key and not anthropic_key:
        missing.append("  gemini.api_key OR anthropic.api_key")

    if missing:
        print(f"\n⚠️  Fill in these fields in config.json:")
        for m in missing: print(m)
        print()
        sys.exit(1)
    return cfg
