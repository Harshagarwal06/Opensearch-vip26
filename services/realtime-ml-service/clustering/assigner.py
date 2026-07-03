"""Cluster assignment using cosine similarity against stored centroids."""
import numpy as np
from config import SIM_THRESHOLD


def assign_cluster(vector, centroids):
    """Return (cluster_id, similarity_score) for a vector against centroids."""
    if centroids is None or vector is None:
        return -1, 0.0
    v = np.array(vector)
    denom = np.linalg.norm(centroids, axis=1) * np.linalg.norm(v)
    denom = np.where(denom == 0, 1e-9, denom)
    sims = np.dot(centroids, v) / denom
    idx = int(np.argmax(sims))
    score = float(np.max(sims))
    if score < SIM_THRESHOLD:
        return -1, score
    return idx, score
