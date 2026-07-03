
"""Enrichment utilities for call transcripts in the search-service.

Includes:
- Sentiment analysis     (DistilBERT + keyword fast-path)
- Intent classification  (zero-shot ML via HuggingFace, keyword fallback)
- Topic classification   (zero-shot ML via HuggingFace, keyword fallback)
- Named-entity extraction (spaCy + regex)
- PII/PCI compliance detection (regex)
- QA scoring             (LLM rubric via llm-service, heuristic fallback)
- Frustration detection  (keyword-tier)
"""
import json
import logging
import os
import re
from typing import Dict, List

try:
    import spacy
    from transformers import pipeline
except ImportError:
    spacy = None
    pipeline = None

logger = logging.getLogger(__name__)

_STATE: Dict = {
    "sentiment_pipeline": None,
    "nlp": None,
    "intent_classifier": None,
    "topic_classifier": None,
}

# ── Zero-shot classification models (configurable, lazy-loaded) ──────────────
INTENT_ZS_MODEL = os.getenv("INTENT_ZS_MODEL", "typeform/distilbart-mnli-12-1")
TOPIC_ZS_MODEL  = os.getenv("TOPIC_ZS_MODEL",  "typeform/distilbart-mnli-12-1")

# Natural-language candidate labels mapped to canonical intent/topic names
_INTENT_CANDIDATES = [
    "customer escalation or complaint",
    "information or status inquiry",
    "billing or payment issue",
    "technical support problem",
    "account update or password reset",
    "subscription cancellation",
    "general inquiry",
]
_INTENT_LABEL_MAP = {
    "customer escalation or complaint": "escalation",
    "information or status inquiry":    "information_request",
    "billing or payment issue":         "payment_issue",
    "technical support problem":        "technical_issue",
    "account update or password reset": "account_update",
    "subscription cancellation":        "subscription_cancellation",
    "general inquiry":                  "others",
}

_TOPIC_CANDIDATES = [
    "billing and payments",
    "technical support",
    "account management",
    "subscription management",
    "customer service inquiry",
    "other topic",
]
_TOPIC_LABEL_MAP = {
    "billing and payments":      "billing",
    "technical support":         "technical_support",
    "account management":        "account",
    "subscription management":   "subscription",
    "customer service inquiry":  "service",
    "other topic":               "others",
}

# ── LLM QA scoring ───────────────────────────────────────────────────────────
LLM_SERVICE_URL = os.getenv("LLM_SERVICE_URL", "http://llm-service:8000")
LLM_QA_ENABLED  = os.getenv("LLM_QA_ENABLED", "false").lower() == "true"

_QA_RUBRIC_PROMPT = (
    "You are a call-centre quality analyst. Score the following transcript on "
    "four dimensions (0-25 points each):\n"
    "1. Greeting (0-25): Did the agent open the call professionally?\n"
    "2. Courtesy (0-25): Did the agent use polite, empathetic language?\n"
    "3. Closing (0-25): Was there a professional farewell?\n"
    "4. Resolution (0-25): Was the customer's issue resolved or appropriately escalated?\n\n"
    "Respond ONLY with a JSON object, no explanation:\n"
    '{{"greeting": <int>, "courtesy": <int>, "closing": <int>, "resolution": <int>}}\n\n'
    "Transcript:\n{text}"
)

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
        label = pipe(text[:512])[0]["label"].upper()  # type: ignore[operator]  # pylint: disable=not-callable
        if label in ["POSITIVE", "LABEL_1"]:
            return "Positive"
        if label in ["NEGATIVE", "LABEL_0"]:
            return "Negative"
    except Exception:  # pylint: disable=broad-exception-caught
        pass

    return "Neutral"


def _get_zero_shot_pipeline(model_name: str, state_key: str):
    """Lazy-load and return a zero-shot-classification pipeline."""
    if _STATE.get(state_key) is None and pipeline:
        try:
            _STATE[state_key] = pipeline(
                "zero-shot-classification",
                model=model_name,
                # run on CPU by default; set device=0 for GPU
            )
            logger.info("[enrichment] Loaded zero-shot classifier: %s", model_name)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("[enrichment] Zero-shot model load failed (%s): %s — using keyword fallback", model_name, exc)
    return _STATE.get(state_key)


def get_intent(text: str) -> str:
    """Classify primary intent — zero-shot ML first, keyword rules as fallback."""
    clf = _get_zero_shot_pipeline(INTENT_ZS_MODEL, "intent_classifier")
    if clf:
        try:
            result = clf(text[:512], candidate_labels=_INTENT_CANDIDATES)
            top_label = result["labels"][0]
            return _INTENT_LABEL_MAP.get(top_label, "others")
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.debug("[enrichment] Zero-shot intent failed: %s", exc)

    # ── Keyword fallback ──────────────────────────────────────────────────────
    t = text.lower()
    if "manager" in t or "escalate" in t:
        return "escalation"
    if "ticket" in t and not any(x in t for x in TECH_STRONG):
        return "information_request"
    if any(x in t for x in ["billing", "invoice", "charged", "payment"]):
        return "payment_issue"
    if any(x in t for x in TECH_STRONG + TECH_WEAK):
        return "technical_issue"
    if any(q in t for q in ["how", "what", "can we", "do you know"]):
        return "information_request"
    if "password" in t:
        return "account_update"
    return "others"


def get_topic(text: str, intent: str) -> str:
    """Classify primary topic — zero-shot ML first, keyword rules as fallback."""
    clf = _get_zero_shot_pipeline(TOPIC_ZS_MODEL, "topic_classifier")
    if clf:
        try:
            result = clf(text[:512], candidate_labels=_TOPIC_CANDIDATES)
            top_label = result["labels"][0]
            return _TOPIC_LABEL_MAP.get(top_label, "others")
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.debug("[enrichment] Zero-shot topic failed: %s", exc)

    # ── Keyword fallback ──────────────────────────────────────────────────────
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
        for phone in re.findall(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b', text)[:3]:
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
    """Heuristic QA score (0-100): greeting + courtesy + closing + resolution."""
    t = text.lower()
    score = 0.0
    if any(x in t for x in ["hello", "hi", "good morning", "good afternoon", "thank you for calling"]):
        score += 25.0
    if any(x in t for x in ["please", "thank you", "happy to help", "apologize"]):
        score += 25.0
    if any(x in t for x in ["bye", "goodbye", "have a great day"]):
        score += 25.0
    if any(x in t for x in ["resolved", "fixed", "help", "solution"]):
        score += 25.0
    return score


def calculate_qa_score_llm(text: str) -> float:
    """LLM-based QA scoring using the llm-service rubric.

    Sends a structured rubric prompt to ``LLM_SERVICE_URL/generate`` and
    parses the four dimension scores (greeting, courtesy, closing, resolution)
    from the JSON response.  Falls back to ``calculate_qa_score()`` when
    ``LLM_QA_ENABLED`` is false, the service is unreachable, or the response
    cannot be parsed.
    """
    if not LLM_QA_ENABLED:
        return calculate_qa_score(text)
    try:
        import httpx  # deferred — not required when LLM_QA_ENABLED=false
        prompt = _QA_RUBRIC_PROMPT.format(text=text[:2000])
        resp = httpx.post(
            f"{LLM_SERVICE_URL}/generate",
            json={"prompt": prompt, "max_tokens": 120, "temperature": 0.0},
            timeout=10.0,
        )
        if resp.status_code == 200:
            raw = resp.json().get("text") or resp.json().get("response") or ""
            match = re.search(r'\{[^}]+\}', raw)
            if match:
                scores = json.loads(match.group())
                total = sum(
                    min(max(int(scores.get(k, 0)), 0), 25)
                    for k in ("greeting", "courtesy", "closing", "resolution")
                )
                logger.debug("[enrichment] LLM QA score=%d  raw=%s", total, scores)
                return float(total)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.debug("[enrichment] LLM QA scoring failed (fallback to heuristic): %s", exc)
    return calculate_qa_score(text)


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
    """Enrich a full call transcript with sentiment, intent, topic, compliance, QA, and frustration."""
    if not transcript_text.strip():
        return {}

    intent = get_intent(transcript_text)
    return {
        "sentiment": analyze_sentiment(transcript_text),
        "intent": intent,
        "topic": get_topic(transcript_text, intent),
        "entities": extract_entities(transcript_text),
        "compliance": check_compliance(transcript_text),
        "qa_score": calculate_qa_score_llm(transcript_text),
        "frustration": detect_frustration(transcript_text),
        "confidence": calculate_confidence(intent, transcript_text),
    }