"""ML enrichment pipeline: embeds, classifies sentiment, and assigns clusters per segment."""
import time

from clustering.assigner import assign_cluster
from embedding.client import embed
from feature_store.client import get_centroids
from sentiment.model import predict
from utils.logger import get_logger

logger = get_logger()  # pylint: disable=invalid-name


class _PipelineState:  # pylint: disable=too-few-public-methods
    """Internal state for the pipeline (centroids cache)."""
    centroids = None


def init():
    """Pre-load centroids from the feature store."""
    _PipelineState.centroids = get_centroids(force_refresh=True)


def process_segment(segment):
    """Enrich a single segment with embedding, sentiment, and cluster assignment."""
    t0 = time.time()
    vec = embed(segment.text)
    sentiment, s_conf = predict(segment.text)
    cluster_id, cluster_score = assign_cluster(vec, _PipelineState.centroids)
    segment.embedding = vec
    segment.sentiment = sentiment
    segment.sentiment_confidence = s_conf
    segment.cluster_id = cluster_id
    segment.cluster_score = cluster_score
    latency = int((time.time() - t0) * 1000)
    logger.info(
        'ml_enrichment_completed',
        extra={
            'event': 'ml_enrichment_completed',
            'call_id': segment.call_id,
            'cluster_id': cluster_id,
            'latency_ms': latency,
        }
    )
    return segment
