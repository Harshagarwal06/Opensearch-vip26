"""Cosine similarity computation for embedding vectors."""
import numpy as np


def cosine(a, b):
    """Compute cosine similarity between two vectors, returning 0.0 for zero-norm inputs."""
    a = np.array(a)
    b = np.array(b)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)
