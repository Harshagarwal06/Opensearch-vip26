"""Speaker-based filtering utilities for transcript verbatims."""
from config import MIN_TEXT_LEN
from segmentation.normalizer import normalize_text


def filter_customer_segments(verbatims):
    """Filter verbatims to customer-only utterances with sufficient text length."""
    out = []
    for v in verbatims:
        if v.get('sp') != 'Customer':
            continue
        text = normalize_text(v.get('w', ''))
        if len(text) < MIN_TEXT_LEN:
            continue
        d = dict(v)
        d['w'] = text
        out.append(d)
    return out
