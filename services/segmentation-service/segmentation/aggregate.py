"""Segment accumulator for building coarse segments from sliding windows."""


class SegmentAccumulator:  # pylint: disable=too-many-instance-attributes
    """Accumulates overlapping windows into a single coarse segment."""

    def __init__(self, first_window, first_vector):
        """Initialise with the first window and its embedding vector."""
        self.window_ids = [first_window['id']]
        self.text_parts = [first_window['text']]
        self.start = first_window.get('start')
        self.end = first_window.get('end')
        self.prev_text = first_window['text']
        self.prev_vector = first_vector
        self.last_similarity = 1.0
        self.last_intent_conf = 1.0
        self.low_confidence = False

    def append(self, window, vector, similarity, intent_confidence, low_confidence=False):
        """Append a new window to this accumulator."""
        self.window_ids.append(window['id'])
        self.text_parts.append(window['text'])
        self.end = window.get('end')
        self.prev_text = window['text']
        self.prev_vector = vector
        self.last_similarity = similarity
        self.last_intent_conf = intent_confidence
        self.low_confidence = self.low_confidence or low_confidence

    def preview_text(self, next_text=None):
        """Return a preview of the accumulated text, optionally appending next_text."""
        parts = list(self.text_parts)
        if next_text:
            parts.append(next_text)
        return ' '.join(parts)

    def to_segment(self, call_id):
        """Serialise the accumulator into a segment dict."""
        return {
            'call_id': call_id,
            'window_ids': self.window_ids,
            'segment': ' '.join(self.text_parts),
            'start': self.start,
            'end': self.end,
            'needs_refinement': self.low_confidence,
            'similarity': self.last_similarity,
            'intent_confidence': self.last_intent_conf,
        }
