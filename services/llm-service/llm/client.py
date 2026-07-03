"""LLM client stub for the llm-service."""

import os
import requests
import json
import logging

logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
MODEL = "llama-3.1-8b-instant"

def call_llm(prompt: str):
    """Call Groq LLM and return a list of labelled text segments."""
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system", 
                "content": "You are a helpful assistant. You must output ONLY a valid JSON array of strings. Do not include markdown formatting like ```json."
            },
            {
                "role": "user", 
                "content": prompt
            }
        ]
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    
    try:
        resp = requests.post(GROQ_URL, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        raw_response = data.get("choices", [{}])[0].get("message", {}).get("content", "[]")
        
        # Clean up any potential markdown formatting
        if raw_response.startswith("```json"):
            raw_response = raw_response[7:-3].strip()
        elif raw_response.startswith("```"):
            raw_response = raw_response[3:-3].strip()
            
        # Parse the JSON array
        labels = json.loads(raw_response)
        # Return the parsed JSON array directly since it now contains dicts with 'id'
        return labels
    except Exception as e:
        logger.error(f"LLM Error: {e}")
        # Return fallback for safety
        return [{"label": "LLM_Error"}]
