"""Sentiment model loader and predictor."""
from pathlib import Path

import joblib

from config import SENTIMENT_MODEL_PATH

MODEL_PATH = Path(SENTIMENT_MODEL_PATH)


class _ModelState:  # pylint: disable=too-few-public-methods
    """Internal state for lazy model loading."""
    instance = None


def load_model():
    """Load and return the sentiment model, caching it after the first load."""
    if _ModelState.instance is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError(f'Sentiment model not found at {MODEL_PATH}')
        _ModelState.instance = joblib.load(MODEL_PATH)
    return _ModelState.instance


def predict(text: str):
    """Return (label, confidence) for a text string using the loaded sentiment model."""
    model = load_model()
    probs = model.predict_proba([text])[0]
    classes = model.classes_
    idx = int(probs.argmax())
    return str(classes[idx]), float(probs[idx])
