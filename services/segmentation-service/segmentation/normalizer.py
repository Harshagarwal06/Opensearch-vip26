"""Text normalisation utilities for transcript preprocessing."""
import re


def normalize_text(text):
    """Collapse whitespace and strip filler words from a transcript string."""
    t = (text or '').strip()
    t = re.sub(r'\s+', ' ', t)
    t = re.sub(r'(um|uh|ah|like)', '', t, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', t).strip()
