"""FastAPI embedding service: single-text and batch embedding endpoints."""
import logging
import os
import warnings
from typing import List

from fastapi import FastAPI
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer  # pylint: disable=import-error
import json
import threading
from kafka import KafkaConsumer, KafkaProducer
import redis
import numpy as np
from enrichment import analyze_sentiment
from clustering.assigner import assign_cluster
from feature_store.client import get_centroids

# Suppress HuggingFace warnings about tokens and symlinks
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

import torch
torch.set_num_threads(1)

logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
warnings.filterwarnings("ignore", category=UserWarning, module="huggingface_hub")

app = FastAPI(title="Embedding Service")

# Load model once at startup
MODEL_NAME = os.getenv("MODEL_NAME", "all-MiniLM-L6-v2")
_model = SentenceTransformer(MODEL_NAME)
_model.encode("warmup")  # reduce first-request latency


class EmbedRequest(BaseModel):  # pylint: disable=too-few-public-methods
    """Request body for single-text embedding."""

    text: str
    tenant: str = "default"


class BatchRequest(BaseModel):  # pylint: disable=too-few-public-methods
    """Request body for batch embedding."""

    texts: List[str]
    tenant: str = "default"


@app.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "ok"}


@app.post("/embed")
def embed(req: EmbedRequest):
    """Embed a single text and return the vector."""
    vector = _model.encode(req.text).tolist()
    return {
        "tenant": req.tenant,
        "vector": vector,
        "dimension": len(vector)
    }


@app.post("/embed/batch")
def embed_batch(req: BatchRequest):
    """Embed a batch of texts and return all vectors."""
    vectors = _model.encode(req.texts).tolist()
    return {
        "tenant": req.tenant,
        "vectors": vectors,
        "dimension": len(vectors[0]) if vectors else 0
    }


def ml_consumer_loop():
    """Background loop to process call segments."""
    consumer = KafkaConsumer(
        "call-segments",
        bootstrap_servers=os.getenv("KAFKA_BROKER", "kafka:9092"),
        value_deserializer=lambda x: json.loads(x.decode("utf-8")),
        enable_auto_commit=True,
        auto_offset_reset="latest",
        group_id="ml-service-group-v4"
    )
    producer = KafkaProducer(
        bootstrap_servers=os.getenv("KAFKA_BROKER", "kafka:9092"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8")
    )
    
    print("Started Realtime ML Kafka Consumer...", flush=True)
    for msg in consumer:
        try:
            event = msg.value
            text = event.get("segment", "")
            tenant = event.get("tenant", "tenanta")
            
            # Use pre-computed embedding from segmentation-service if available!
            vector = event.get("embedding")
            if not vector and text:
                vector = _model.encode(text).tolist()
            elif not vector:
                vector = [0.0] * 384
                
            sentiment_val = analyze_sentiment(text) if text else "Neutral"
                
            cluster_id = event.get("cluster_id")
            cluster_score = event.get("cluster_score", 1.0)
            if cluster_id is None:
                try:
                    centroids = get_centroids()
                except Exception:
                    centroids = None
                cluster_id, cluster_score = assign_cluster(vector, centroids)
                
            enriched = {
                "call_id": event["call_id"],
                "text": text,
                "start": event.get("start"),
                "end": event.get("end"),
                "window_ids": event.get("window_ids", []),
                "needs_refinement": event.get("needs_refinement", False),
                "embedding": vector,
                "sentiment": sentiment_val,
                "sentiment_confidence": 1.0,
                "cluster_id": cluster_id,
                "cluster_score": cluster_score
            }
            producer.send("ml-enriched-segments", value=enriched)
            # Flush periodically or on every message depending on load
            producer.flush()
            print(f"DEBUG: Enriched and published segment for {event.get('call_id')}", flush=True)
        except Exception as e:
            print(f"Error in ML consumer: {e}", flush=True)

@app.on_event("startup")
def startup_event():
    """Start the background consumer."""
    thread = threading.Thread(target=ml_consumer_loop, daemon=True)
    thread.start()
