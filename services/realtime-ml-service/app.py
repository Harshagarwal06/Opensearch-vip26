"""Realtime ML service: reads call segments from Kafka, enriches and re-publishes them."""
# pylint: disable=duplicate-code
import json
import os

import numpy as np
import redis
import requests
from kafka import KafkaConsumer, KafkaProducer

from enrichment import enrich_call_transcript
from dragonfly_schema import Keys

# ---- CONFIG ----
KAFKA = os.getenv("KAFKA_BROKER", "kafka:9092")
INPUT_TOPIC = os.getenv("INPUT_TOPIC", "legacy-call-segments")
OUTPUT_TOPIC = os.getenv("OUTPUT_TOPIC", "ml-enriched-segments")
EMBED_URL = os.getenv("EMBED_URL", "http://embedding-service/embed")
TENANT = os.getenv("TENANT", "tenanta")
K = Keys(TENANT)

# ---- SETUP ----
consumer = KafkaConsumer(
    INPUT_TOPIC,
    bootstrap_servers=KAFKA,
    value_deserializer=lambda x: json.loads(x.decode("utf-8")),
    enable_auto_commit=True,
    group_id="ml-consumer"
)

producer = KafkaProducer(
    bootstrap_servers=KAFKA,
    value_serializer=lambda v: json.dumps(v).encode("utf-8")
)

r = redis.Redis(host="dragonfly", port=6379)


def get_centroids():
    """Fetch cluster centroids from Redis for the given tenant."""
    data = r.get(K.ml.centroids())
    return np.array(json.loads(data)) if data else None


def embed(text):
    """Request an embedding vector for *text* from the embedding service."""
    res = requests.post(EMBED_URL, json={"text": text}, timeout=10)
    return res.json()["vector"]


def assign_cluster(vector, centroids):
    """Return the best-matching cluster ID, or -1 if similarity is below threshold."""
    if centroids is None:
        return -1
    v = np.array(vector)
    sims = np.dot(centroids, v) / (
        np.linalg.norm(centroids, axis=1) * np.linalg.norm(v)
    )
    score = np.max(sims)
    cluster_id = int(np.argmax(sims))
    return cluster_id if score >= 0.4 else -1


def main():
    """Start the realtime ML enrichment consumer loop."""
    print("Starting Realtime ML Service...")
    for msg in consumer:
        try:
            tx = msg.value
            call_id = (
                tx.get("metadata", {}).get("ContactID")
                or tx.get("call_id")
                or tx.get("mediaId")
                or "unknown_call_id"
            )
            segments = tx.get("extracted_segments", [])
            centroids = get_centroids()

            full_text = "\n".join(
                f"{s['speaker']}: {s['text']}" for s in segments if s.get("text")
            )
            enrich_res = enrich_call_transcript(full_text)

            final_segments = []
            for s in segments:
                text_content = s.get("text", "")
                if not text_content or len(text_content) < 10:
                    vector = []
                    cluster_id = -1
                else:
                    vector = embed(text_content)
                    cluster_id = assign_cluster(vector, centroids)

                final_segments.append({
                    "speaker": s.get("speaker", "unknown"),
                    "text": text_content,
                    "start_time": s.get("time", 0),
                    "end_time": s.get("time", 0),
                    "embedding": vector,
                    "cluster_id": cluster_id
                })

            tx["enrich_res"] = enrich_res
            tx["final_segments"] = final_segments
            producer.send(OUTPUT_TOPIC, value=tx)
            print(f"Enriched data for call {call_id} and published to {OUTPUT_TOPIC}")

        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"Error processing message: {e}")


if __name__ == "__main__":
    main()
