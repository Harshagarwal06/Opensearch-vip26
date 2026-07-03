"""Drift detection utilities for the monitoring-service."""
import numpy as np


def embedding_drift_score(baseline_mean, current_vectors):
    """Compute the L2 distance between baseline mean and current vector mean."""
    if not current_vectors:
        return 0.0
    base = np.array(baseline_mean)
    curr = np.mean(np.array(current_vectors), axis=0)
    return float(np.linalg.norm(curr - base))


def cluster_drift_score(baseline_dist, current_cluster_ids):
    """Compute the L2 distance between normalised baseline and current cluster distributions."""
    if not current_cluster_ids:
        return 0.0
    base = np.array(baseline_dist, dtype=float)
    cur = np.bincount(current_cluster_ids, minlength=len(base)).astype(float)
    if base.sum() > 0:
        base /= base.sum()
    if cur.sum() > 0:
        cur /= cur.sum()
    return float(np.linalg.norm(cur - base))
