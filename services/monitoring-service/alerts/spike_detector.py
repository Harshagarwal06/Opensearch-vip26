"""Spike detection utilities for the monitoring-service."""


def unknown_spike_ratio(cluster_ids):
    """Return the fraction of cluster IDs that are -1 (unknown)."""
    if not cluster_ids:
        return 0.0
    return sum(1 for x in cluster_ids if x == -1) / len(cluster_ids)


def negative_spike_ratio(sentiments):
    """Return the fraction of sentiment labels that are negative."""
    if not sentiments:
        return 0.0
    return sum(1 for s in sentiments if s == "negative") / len(sentiments)
