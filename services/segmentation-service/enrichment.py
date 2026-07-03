"""Enrichment utilities for call transcripts: sentiment, intent, topic, compliance, QA."""
import logging
import re
from typing import Dict, List

try:
    from transformers import pipeline
except ImportError:
    pipeline = None

logger = logging.getLogger(__name__)

_STATE: Dict = {"sentiment_pipeline": None}

# SIGNALS
TECH_STRONG = [
    "cannot", "not working", "failed", "error", "won't",
    "not responding", "won't power up", "doesn't open",
    "fix it", "please fix", "broken", "critical"
]

TECH_WEAK = ["issue", "problem", "bug", "wrong", "happening"]
EMOTIONAL = ["angry", "worst", "frustrated", "unacceptable", "terrible", "bad"]

# TOPIC KEYWORDS
TOPIC_KEYWORDS = {
    "billing": ["billing", "invoice", "charge", "payment"],
    "technical_support": TECH_STRONG + TECH_WEAK + [
        "software", "hardware", "download", "system", "server",
        "network", "screen", "application", "login", "recording"
    ],
    "account": ["password", "email", "profile", "account", "username"],
    "subscription": ["cancel", "close", "subscription"],
    "service": ["ticket", "follow up", "status"]
}


def get_sentiment_pipeline():
    """Return the lazy-loaded HuggingFace sentiment pipeline."""
    if _STATE["sentiment_pipeline"] is None and pipeline:
        try:
            _STATE["sentiment_pipeline"] = pipeline(
                "sentiment-analysis",
                model="distilbert-base-uncased-finetuned-sst-2-english"
            )
        except Exception:  # pylint: disable=broad-exception-caught
            pass
    return _STATE["sentiment_pipeline"]


def analyze_sentiment(text: str) -> str:
    """Classify text sentiment as Positive, Negative, or Neutral."""
    t = text.lower()
    pipe = get_sentiment_pipeline()
    if any(x in t for x in TECH_STRONG) or any(x in t for x in EMOTIONAL):
        return "Negative"
    if any(x in t for x in TECH_WEAK):
        return "Neutral"
    if not pipe:
        return "Neutral"
    try:
        result = pipe(text[:512])  # type: ignore[operator]  # pylint: disable=not-callable
        label = result[0]["label"].upper()
        if label in ["POSITIVE", "LABEL_1"]:
            return "Positive"
        if label in ["NEGATIVE", "LABEL_0"]:
            return "Negative"
    except Exception:  # pylint: disable=broad-exception-caught
        pass
    return "Neutral"


def get_intent(text: str) -> str:
    """Classify the primary intent of a transcript text."""
    t = text.lower()
    if re.search(r"\b(?:manager|supervisor|escalate|lawyer|unacceptable|complain(?:t)?|speak to someone else|higher up)\b", t):
        return "escalation"
    if re.search(r"\b(?:invoice|charge(?:d)?|credit card|refund|payment|money|double billed|subscription fee|bill|charged me)\b", t):
        return "billing issue"
    if re.search(r"\b(?:password|username|login|profile|update email|locked out|change address|my account|cancel account)\b", t):
        return "account"
    if re.search(r"\b(?:broken|not working|fail(?:ed|ing)?|error|bug|crash(?:ed)?|won't turn on|offline|frozen|glitch|software|hardware|loading)\b", t):
        return "technical issue"
    if re.search(r"\b(?:how do i|what is|can you explain|tell me about|where is|policy|i have a question|do you know)\b", t):
        return "information request"
    if re.search(r"\b(?:ticket|status|follow up|schedule|appointment|dispatch|technician|repair|maintenance)\b", t):
        return "service_request"
    return "unknown"


def get_topic(text: str, intent: str) -> str:
    """Derive the primary topic from text keywords, falling back to intent."""
    t = text.lower()
    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(k in t for k in keywords):
            return topic
    if intent in ["technical issue", "escalation"]:
        return "technical_support"
    if intent == "billing issue":
        return "billing"
    if intent in ["information request", "service_request"]:
        return "service"
    return "unknown"


def extract_entities(text: str) -> List[Dict]:  # pylint: disable=unused-argument
    """Extract named entities from text (placeholder implementation)."""
    return []


def check_compliance(text: str) -> Dict:
    """Scan text for PII/PCI patterns and return a compliance flag dict."""
    flags = []
    if re.search(r'\S+@\S+', text):
        flags.append("PII")
    if re.search(r'\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b', text):
        flags.append("PCI")
    if re.search(r'\b\d{3}[- ]?\d{3}[- ]?\d{4}\b', text):
        flags.append("PII")
    return {"compliance_flag": len(flags) > 0, "types": list(set(flags))}


def calculate_qa_score(text: str) -> float:
    """Score call quality based on greeting, courtesy, closing, and resolution cues."""
    t = text.lower()
    score = 0.0
    if any(x in t for x in ["hello", "hi", "good morning", "good afternoon"]):
        score += 25.0
    if any(x in t for x in ["please", "thank you", "happy to help", "apologize"]):
        score += 25.0
    if any(x in t for x in ["bye", "goodbye", "have a great day"]):
        score += 25.0
    if any(x in t for x in ["resolved", "fixed", "help", "solution"]):
        score += 25.0
    return score


def detect_frustration(text: str) -> str:
    """Detect customer frustration level from transcript text."""
    t = text.lower()
    if "manager" in t or "escalate" in t:
        return "High"
    if any(x in t for x in TECH_STRONG):
        return "Medium"
    return "Low"


def enrich_call_transcript(transcript_text: str) -> Dict:
    """Enrich a call transcript with sentiment, intent, topic, compliance, QA, and frustration."""
    if not transcript_text.strip():
        return {}
    intent = get_intent(transcript_text)
    return {
        "sentiment": analyze_sentiment(transcript_text),
        "intent": intent,
        "topic": get_topic(transcript_text, intent),
        "compliance": check_compliance(transcript_text),
        "qa_score": calculate_qa_score(transcript_text),
        "frustration": detect_frustration(transcript_text),
        "confidence": 0.85
    }
