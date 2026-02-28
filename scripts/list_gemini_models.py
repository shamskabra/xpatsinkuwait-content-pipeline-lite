
import os
import google.generativeai as genai
from scripts.config_loader import load_config

def list_models():
    config = load_config()
    api_key = config.get("gemini", {}).get("api_key")
    
    if not api_key:
        print("No Gemini API key found.")
        return

    genai.configure(api_key=api_key)
    
    print("Listing available models...")
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
             print(f"Content Generation: {m.name}")
        if 'generateImages' in m.supported_generation_methods: # hypothetical method name, let's print all
             print(f"Image Generation: {m.name}")
        print(f"Model: {m.name} | Methods: {m.supported_generation_methods}")

if __name__ == "__main__":
    list_models()
