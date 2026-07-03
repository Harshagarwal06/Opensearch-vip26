"""Sliding-window creation over customer utterances."""
from config import WINDOW_SIZE, WINDOW_STRIDE


def create_windows(segments, size=WINDOW_SIZE, stride=WINDOW_STRIDE):
    """Slide a fixed-size window over *segments* and return a list of window dicts."""
    windows = []
    i = 0
    while i < len(segments):
        chunk = segments[i:i + size]
        if not chunk:
            break
        windows.append({
            'id': len(windows),
            'text': ' '.join([c['w'] for c in chunk]),
            'start': chunk[0].get('s'),
            'end': chunk[-1].get('e'),
            'items': chunk
        })
        if i + size >= len(segments):
            break
        i += max(1, stride)
    return windows
