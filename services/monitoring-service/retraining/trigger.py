"""Retraining trigger logic for the monitoring-service."""


def should_trigger_retraining(embedding_drift, cluster_drift, emb_th=0.5, clus_th=0.2):
    """Return True if either drift score exceeds its threshold."""
    return embedding_drift > emb_th or cluster_drift > clus_th
