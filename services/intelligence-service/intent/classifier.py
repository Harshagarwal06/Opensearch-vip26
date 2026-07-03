import re

INTENT_RULES = {
    "escalation": [
        r"\b(?:manager|supervisor|escalate|lawyer|unacceptable|complain(?:t)?|speak to someone else|higher up)\b"
    ],
    "billing issue": [
        r"\b(?:invoice|charge(?:d)?|credit card|refund|payment|money|double billed|subscription fee|bill|charged me)\b"
    ],
    "account": [
        r"\b(?:password|username|login|profile|update email|locked out|change address|my account|cancel account)\b"
    ],
    "technical issue": [
        r"\b(?:broken|not working|fail(?:ed|ing)?|error|bug|crash(?:ed)?|won't turn on|offline|frozen|glitch|software|hardware|loading)\b"
    ],
    "information request": [
        r"\b(?:how do i|what is|can you explain|tell me about|where is|policy|i have a question|do you know)\b"
    ],
    "service_request": [
        r"\b(?:ticket|status|follow up|schedule|appointment|dispatch|technician|repair|maintenance)\b"
    ]
}

COMPILED_RULES = {
    intent: [re.compile(pattern) for pattern in patterns]
    for intent, patterns in INTENT_RULES.items()
}

def classify(text):
    t = text.lower()
    word_count = len(t.split())
    
    # 1. Smarter negation check (Drop confidence if negated, but only for short text)
    # In large chunks, saying "no" or "don't" shouldn't automatically invalidate the rule.
    is_negated = False
    if word_count <= 15:
        is_negated = bool(re.search(r"\b(?:not|don't|didn't|never|no)\b", t))
        
    base_confidence = 0.5 if is_negated else 0.85

    # 2. Iterate through rules
    for intent, regex_list in COMPILED_RULES.items():
        for regex in regex_list:
            if regex.search(t):
                # If matched but negated, confidence drops (0.5), which routes to LLM
                return intent, base_confidence

    # 3. Fallback
    return "unknown", 0.4
