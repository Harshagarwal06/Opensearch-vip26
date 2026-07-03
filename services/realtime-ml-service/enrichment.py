"""Enrichment utilities for call transcripts: sentiment, intent, topic, compliance, QA."""
import logging
import re
from typing import Dict, List

try:
    import spacy
    from transformers import pipeline
except ImportError:
    spacy = None
    pipeline = None

logger = logging.getLogger(__name__)

_STATE: Dict = {"sentiment_pipeline": None, "nlp": None}

# SIGNALS
TECH_STRONG = [
    "cannot", "not working", "failed", "error", "won't",
    "not responding", "won't power up", "doesn't open"
]

TECH_WEAK = ["issue", "problem", "bug"]
EMOTIONAL = ["angry", "worst", "frustrated", "unacceptable"]
MEDIUM_FRUSTRATION = [
    "not working", "cannot", "error", "failed",
    "not responding", "can't"
]
LOW_FRUSTRATION = ["issue", "problem"]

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

NUMBER_WORD_MAP = {
    "zero": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9"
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


def get_spacy_nlp():
    """Return the lazy-loaded spaCy NLP model."""
    if _STATE["nlp"] is None and spacy:
        try:
            _STATE["nlp"] = spacy.load("en_core_web_sm")
        except Exception:  # pylint: disable=broad-exception-caught
            pass
    return _STATE["nlp"]


def normalize(text: str) -> str:
    """Normalise text: lowercase and replace number words with digits."""
    words = text.lower().split()
    return " ".join([NUMBER_WORD_MAP.get(w, w) for w in words])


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

    if "manager" in t or "escalate" in t:
        return "escalation"

    if any(x in t for x in ["billing", "invoice", "charged", "payment"]):
        return "payment_issue"

    if any(x in t for x in TECH_STRONG + TECH_WEAK):
        return "technical_issue"

    info_ticket = "ticket" in t and not any(x in t for x in TECH_STRONG)
    info_question = any(q in t for q in ["how", "what", "can we", "do you know"])
    if info_ticket or info_question:
        return "information_request"

    if "password" in t:
        return "account_update"

    return "others"


def get_topic(text: str, intent: str) -> str:
    """Derive the primary topic from text keywords, falling back to intent."""
    t = text.lower()

    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(k in t for k in keywords):
            return topic

    if intent in ["technical_issue", "escalation"]:
        return "technical_support"
    if intent == "payment_issue":
        return "billing"
    if intent == "information_request":
        return "service"

    return "others"


def extract_entities(text: str) -> List[Dict]:
    """Extract named entities using spaCy NER with regex fallback for emails and phones."""
    results = []

    nlp_model = get_spacy_nlp()
    if nlp_model:
        try:
            doc = nlp_model(text[:2000])
            results = [{"text": ent.text, "label": ent.label_} for ent in doc.ents]
        except Exception:  # pylint: disable=broad-exception-caught
            pass

    if not any(e["label"] == "EMAIL" for e in results):
        for email in re.findall(r'[\w\.-]+@[\w\.-]+', text)[:3]:
            results.append({"text": email, "label": "EMAIL"})

    if not any(e["label"] == "PHONE" for e in results):
        for phone in re.findall(r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b', text)[:3]:
            results.append({"text": phone, "label": "PHONE"})

    return results


def check_compliance(text: str) -> Dict:
    """Scan text for PII/PCI patterns and return a compliance flag dict."""
    t = normalize(text)
    flags = []

    if re.search(r'\S+@\S+', text):
        flags.append("PII")
    if re.search(r'\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b', t):
        flags.append("PCI")
    if re.search(r'\b\d{3}[- ]?\d{3}[- ]?\d{4}\b', t):
        flags.append("PII")

    return {"compliance_flag": len(flags) > 0, "types": list(set(flags))}


def calculate_qa_score(text: str) -> float:
    """Score call quality based on greeting, courtesy, closing, and resolution cues."""
    t = text.lower()
    score = 0.0
    greetings = ["hello", "hi", "good morning", "good afternoon", "thank you for calling"]
    if any(x in t for x in greetings):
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
    if any(x in t for x in MEDIUM_FRUSTRATION):
        return "Medium"
    return "Low"


def calculate_confidence(intent: str, text: str) -> float:
    """Estimate classification confidence from intent type and signal strength."""
    t = text.lower()
    score = 0.5
    if intent in ["technical_issue", "escalation"]:
        score += 0.2
    if any(x in t for x in TECH_STRONG):
        score += 0.2
    if any(x in t for x in EMOTIONAL):
        score += 0.1
    return round(min(score, 1.0), 2)


def enrich_call_transcript(transcript_text: str) -> Dict:
    """Enrich a full call transcript with sentiment, intent, topic, compliance, QA, and frustration.
    """
    if not transcript_text.strip():
        return {}

    intent = get_intent(transcript_text)
    return {
        "sentiment": analyze_sentiment(transcript_text),
        "intent": intent,
        "topic": get_topic(transcript_text, intent),
        "entities": extract_entities(transcript_text),
        "compliance": check_compliance(transcript_text),
        "qa_score": calculate_qa_score(transcript_text),
        "frustration": detect_frustration(transcript_text),
        "confidence": calculate_confidence(intent, transcript_text),
    }
