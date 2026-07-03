"""Prompt builder for the llm-service label task."""


import json

def build_prompt(texts):
    """Join *texts* into a strict JSON prompt with IDs for Ollama."""
    payload = [{"id": i, "text": text} for i, text in enumerate(texts)]
    
    prompt = (
        "You are a customer service intent classifier. Classify the following customer statements "
        "into one of these intents: Technical Issue, Payment Issue, Information Request, Account Update, Escalation, or Others.\n"
        "Respond ONLY with a valid JSON array of objects. Each object MUST have an 'id' matching the input and a 'label' for the intent.\n"
        "Example output: [{\"id\": 0, \"label\": \"Others\"}, {\"id\": 1, \"label\": \"Escalation\"}]\n\n"
        "Texts:\n"
    )
    prompt += json.dumps(payload, indent=2)
    return prompt
