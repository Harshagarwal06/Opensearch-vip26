"""Nightly batch ML job: clusters call embeddings and pushes centroids to DragonflyDB."""
# pylint: disable=import-error
import json
import logging
import os

import numpy as np
import redis
from opensearchpy import OpenSearch
from sklearn.cluster import KMeans  # pylint: disable=import-error

from dragonfly_schema import Keys

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

OPENSEARCH_HOST = os.getenv("OPENSEARCH_SERVICE_HOST", "opensearch")
OPENSEARCH_PORT = int(os.getenv("OPENSEARCH_SERVICE_PORT", "9200"))
REDIS_HOST = os.getenv("REDIS_HOST", "dragonfly")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
INDEX_NAME = "speech_transcripts_nested"
TENANT = os.getenv("TENANT", "tenanta")
NUM_CLUSTERS = int(os.getenv("NUM_CLUSTERS", "6"))
K = Keys(TENANT)


def get_opensearch_client():
    """Create and return an OpenSearch client."""
    return OpenSearch(
        hosts=[{"host": OPENSEARCH_HOST, "port": OPENSEARCH_PORT}],
        http_compress=True,
        use_ssl=False,
        verify_certs=False,
        ssl_assert_hostname=False,
        ssl_show_warn=False,
    )


def fetch_embeddings(client):
    """Fetch up to 5000 segment embeddings from OpenSearch; return empty list on failure."""
    logger.info("Fetching historical call documents from %s...", INDEX_NAME)
    try:
        if not client.indices.exists(index=INDEX_NAME):
            logger.warning("Index %s does not exist yet. No historical data.", INDEX_NAME)
            return []

        res = client.search(
            index=INDEX_NAME,
            body={
                "query": {"match_all": {}},
                "_source": ["chunks.embedding"]
            },
            size=5000
        )

        embeddings = []
        hits = res.get("hits", {}).get("hits", [])
        logger.info("Retrieved %d documents.", len(hits))

        for hit in hits:
            source = hit.get("_source", {})
            chunks = source.get("chunks", [])
            for chunk in chunks:
                emb = chunk.get("embedding")
                if emb and len(emb) > 0:
                    embeddings.append(emb)

        return embeddings
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.error("Error fetching from OpenSearch: %s", e)
        return []


def run_clustering(embeddings, k):
    """Run KMeans on *embeddings* with up to *k* clusters; return centroid list."""
    logger.info("Running KMeans clustering on %d segments with K=%d...", len(embeddings), k)
    vectors = np.array(embeddings)

    actual_k = min(k, len(vectors))
    if actual_k < 1:
        return []

    kmeans = KMeans(n_clusters=actual_k, random_state=42, n_init=10)
    kmeans.fit(vectors)
    return kmeans.cluster_centers_.tolist()


def push_to_dragonfly(centroids):
    """Push *centroids* to DragonflyDB as a JSON-encoded Redis key."""
    logger.info(
        "Pushing %d centroids to DragonflyDB (host: %s)...", len(centroids), REDIS_HOST
    )
    try:
        redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT)
        redis_client.ping()

        key = K.seg.centroids()
        redis_client.set(key, json.dumps(centroids))
        logger.info("Successfully saved centroids to Redis key '%s'.", key)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.error("Error pushing to DragonflyDB: %s", e)


def main():
    """Run the nightly batch ML job: fetch, cluster, and publish centroids."""
    logger.info("Starting Nightly Batch ML Job...")

    client = get_opensearch_client()
    embeddings = fetch_embeddings(client)

    if not embeddings:
        logger.warning("No embeddings found in OpenSearch. Nothing to cluster.")
        return

    logger.info("Extracted %d valid segment embeddings for clustering.", len(embeddings))

    centroids = run_clustering(embeddings, NUM_CLUSTERS)

    if not centroids:
        logger.warning("Clustering failed or produced empty centroids.")
        return

    push_to_dragonfly(centroids)
    logger.info("Batch ML Job completed successfully!")


if __name__ == "__main__":
    main()
