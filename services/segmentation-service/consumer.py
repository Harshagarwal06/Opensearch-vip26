"""Segmentation consumer: enriches transcripts and indexes them into OpenSearch."""
# pylint: disable=duplicate-code
import json
import os
import traceback
from datetime import datetime

import numpy as np
import redis
from kafka import KafkaConsumer, KafkaProducer
from opensearchpy import OpenSearch

from embedding.client import embed_batch
from pipeline.hybrid_segment_pipeline import process_transcript
from enrichment import enrich_call_transcript
from dragonfly_schema import Keys
KAFKA = os.getenv("KAFKA_BROKER", "kafka:9092")
OS_HOST = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
EMBED_URL = os.getenv("EMBED_URL", "http://realtime-ml-service:8005/embed")
TENANT = os.getenv("TENANT", "tenanta")
K = Keys(TENANT)

# ---- SETUP ----
os_client = OpenSearch(OS_HOST)
r = redis.Redis(host="dragonfly", port=6379)

INTENT_MAP = {
    "escalation": "Escalation",
    "technical issue": "Technical Issue",
    "billing issue": "Billing Issue",
    "account": "Account",
    "information request": "Information Request",
    "service_request": "Service Request",
    "unknown": "Unknown"
}

OS_INDICES = ["speech_transcripts_nested", "speech_transcripts_flat"]


def get_consumer():
    """Create and return a Kafka consumer for call-transcripts."""
    return KafkaConsumer(
        "call-transcripts",
        bootstrap_servers=KAFKA,
        value_deserializer=lambda x: json.loads(x.decode("utf-8")),
        enable_auto_commit=True,
        auto_offset_reset="latest",
        group_id="ml-consumer"
    )


def get_centroids():
    """Fetch cluster centroids from Redis for the given tenant."""
    try:
        data = r.get(K.seg.centroids())
        if data:
            parsed = json.loads(data)
            if isinstance(parsed, dict) and "value" in parsed:
                parsed = parsed["value"]
            return np.array(parsed)
        return None
    except Exception:  # pylint: disable=broad-exception-caught
        return None


# Removed local embed and assign_cluster functions since they are handled downstream


def assign_cluster(vector, centroids):
    """Assign a cluster ID to a vector using cosine similarity."""
    if centroids is None or vector is None:
        return -1
    v = np.array(vector)
    norms = np.linalg.norm(centroids, axis=1) * np.linalg.norm(v)
    sims = np.dot(centroids, v) / norms
    score = float(np.max(sims))
    cluster_id = int(np.argmax(sims))
    return cluster_id if score >= 0.4 else -1


def extract_segments(tx):
    """Extract and fuse speaker turns from a transcript payload."""
    items = []
    if isinstance(tx.get("segments"), list):
        items = tx["segments"]
    elif tx.get("plainTextTime", {}).get("verbatims"):
        items = tx["plainTextTime"]["verbatims"]
    elif tx.get("transcript_detailed", {}).get("words"):
        items = tx["transcript_detailed"]["words"]
    elif isinstance(tx, list):
        items = tx

    segments = []
    current_speaker = None
    current_text = []
    start_time = 0.0
    end_time = 0.0

    print(f"Extracting segments from {len(items)} items", flush=True)

    for item in items:
        if not isinstance(item, dict):
            continue
        speaker = str(
            item.get("sp") or item.get("speaker")
            or item.get("role") or "unknown"
        ).strip().lower()
        text = str(
            item.get("w") or item.get("text")
            or item.get("transcript") or item.get("message") or ""
        ).strip()
        if not text:
            continue

        s_val = float(item.get("s") or item.get("start_time") or 0.0)
        e_val = float(item.get("e") or item.get("end_time") or (s_val + 0.1))
        s_time = s_val / 1000.0 if s_val > 1000 else s_val
        e_time = e_val / 1000.0 if e_val > 1000 else e_val

        if speaker != current_speaker and current_text:
            segments.append({
                "speaker": current_speaker,
                "text": " ".join(current_text),
                "start": start_time,
                "end": end_time
            })
            current_text = []
            current_speaker = speaker
            start_time = s_time
        elif not current_text:
            current_speaker = speaker
            start_time = s_time

        current_text.append(text)
        end_time = e_time

    if current_text:
        segments.append({
            "speaker": current_speaker,
            "text": " ".join(current_text),
            "start": start_time,
            "end": end_time
        })
    print(f"Fused into {len(segments)} turns", flush=True)
    return segments


def _resolve_ids(meta, tx):
    """Extract call_id, agent_id, and customer_id from metadata and payload."""
    call_id = (
        meta.get("ContactID") or meta.get("Contact_id")
        or meta.get("transaction_id") or tx.get("call_id")
        or tx.get("mediaId") or f"unid_{int(datetime.now().timestamp())}"
    )
    agent_id = (
        meta.get("AgentName") or meta.get("Agent_name")
        or meta.get("EmployeeName") or meta.get("AgentID")
        or meta.get("AgentPBXID") or meta.get("Agent")
        or meta.get("User_name") or tx.get("agent_id") or "Unknown"
    )
    customer_id = (
        meta.get("CustomerID") or meta.get("Customer_id")
        or meta.get("Personal_id") or meta.get("org_id")
        or meta.get("Customer_name") or tx.get("customer_id") or "Unknown"
    )
    return call_id, agent_id, customer_id


def _assign_gaps(segments):
    """Assign gap_before field to each segment in-place."""
    if not segments:
        return
    segments[0]["gap_before"] = segments[0]["start"]
    max_end = segments[0]["end"]
    for seg in segments[1:]:
        gap = seg["start"] - max_end if seg["start"] > max_end else 0.0
        seg["gap_before"] = max(0.0, gap)
        max_end = max(max_end, seg["end"])


def _process_segments(segments):
    """Compute talk times and prepare basic segments without ML embeddings."""
    final_segments = []
    final_chunks = []
    agent_talk = 0.0
    cust_talk = 0.0
    for s in segments:
        text_content = s.get("text", "")
        duration = max(0.0, s["end"] - s["start"])
        if s["speaker"] == "agent":
            agent_talk += duration
        else:
            cust_talk += duration
            
        final_segments.append({
            "speaker": s["speaker"].title(),
            "text": text_content,
            "start_time": float(s["start"]),
            "end_time": float(s["end"]),
            "gap_before": float(s.get("gap_before", 0.0))
        })
    return final_segments, final_chunks, agent_talk, cust_talk


class _DocBuilder:  # pylint: disable=too-few-public-methods
    """Bundles parameters for building an OpenSearch document."""

    def __init__(self, call_id, meta, tx, agent_id, customer_id):
        """Initialise with call identifiers and raw payload."""
        self.call_id = call_id
        self.meta = meta
        self.tx = tx
        self.agent_id = agent_id
        self.customer_id = customer_id

    def build(self, enrich_res, final_segments, final_chunks,  # pylint: disable=too-many-arguments,too-many-positional-arguments
               agent_talk, cust_talk, segments):
        """Assemble and return the OpenSearch document dict."""
        qa_score = enrich_res.get("qa_score", 0.0)
        if qa_score <= 1.0:
            qa_score *= 100.0
        duration_total = max(s["end"] for s in segments) if segments else 0
        silence_val = max(0, duration_total - (agent_talk + cust_talk))
        raw_intent = enrich_res.get("intent", "unknown")
        mapped_intent = INTENT_MAP.get(raw_intent, raw_intent.replace("_", " ").title())
        mapped_topic = enrich_res.get("topic", "others").replace("_", " ").title()
        return {
            "call_id": str(self.call_id),
            "call_date": (
                self.meta.get("CallDate") or self.meta.get("AUDIO_START_TIME")
                or self.tx.get("call_date") or datetime.now().strftime("%Y-%m-%d")
            ),
            "agent_id": str(self.agent_id),
            "customer_id": str(self.customer_id),
            "overall_sentiment": enrich_res.get("sentiment", "Neutral"),
            "primary_intent": mapped_intent,
            "primary_topic": mapped_topic,
            "frustration_level": enrich_res.get("frustration", "Low"),
            "qa_score": float(qa_score),
            "entities": enrich_res.get("entities", []),
            "total_agent_talk_time": int(agent_talk),
            "total_customer_talk_time": int(cust_talk),
            "silence_time": int(silence_val),
            "duration_seconds": int(duration_total),
            "segments": final_segments,
            "chunks": final_chunks,
            "timestamp": datetime.now().isoformat()
        }


def _index_doc(doc, call_id):
    """Index the document into all configured OpenSearch indices."""
        
    for idx in OS_INDICES:
        try:
            os_client.index(
                index=idx, 
                id=call_id, 
                body=doc, 
                refresh=True
            )
            print(f"Indexed {call_id} into {idx} with updated Enrichment", flush=True)
        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"Error indexing {call_id} into {idx}: {e}", flush=True)


def _enrich_and_index(tx, meta, call_id, agent_id, customer_id, segments):
    """Initialize OpenSearch document and publish semantic chunks to Kafka."""
    _assign_gaps(segments)
    final_segments, final_chunks, agent_talk, cust_talk = _process_segments(segments)
    
    # Stitch text for call-level enrichment
    full_text = "\n".join([f"{s['speaker']}: {s['text']}" for s in final_segments])
    enrich_res = enrich_call_transcript(full_text)
    
    # Pass the real enrichment dict to build call-level metrics instantly
    builder = _DocBuilder(call_id, meta, tx, agent_id, customer_id)
    doc = builder.build(enrich_res, final_segments, final_chunks, agent_talk, cust_talk, segments)

    # Now run the advanced semantic chunking pipeline to create the ML-ready chunks
    chunks = process_transcript(tx)
    if not chunks:
        print(f"No semantic chunks generated for {call_id}", flush=True)
        return
        
    # Generate embeddings for the final chunks
    chunk_texts = [chunk["segment"] for chunk in chunks]
    embeddings = embed_batch(chunk_texts)
    
    # Fetch centroids for clustering
    centroids = get_centroids()
        
    producer = KafkaProducer(
        bootstrap_servers=KAFKA,
        value_serializer=lambda v: json.dumps(v).encode("utf-8")
    )
    
    for idx, chunk in enumerate(chunks):
        vector = embeddings[idx] if idx < len(embeddings) else None
        cluster_id = assign_cluster(vector, centroids)
        
        # Re-add to final_chunks so the doc has it immediately!
        final_chunks.append({
            "segment": chunk["segment"],
            "start_time": chunk.get("start", 0),
            "end_time": chunk.get("end", 0),
            "embedding": vector,
            "cluster_id": cluster_id,
            "sentiment": "Neutral",
            "label": "pending_llm"
        })
        
        event = {
            "call_id": call_id,
            "segment": chunk["segment"],
            "start": chunk.get("start"),
            "end": chunk.get("end"),
            "window_ids": chunk.get("window_ids", [idx]),
            "needs_refinement": chunk.get("needs_refinement", False),
            "embedding": vector,
            "cluster_id": cluster_id
        }
        producer.send("call-segments", value=event)

    # Index the document now that final_chunks is fully populated!
    _index_doc(doc, call_id)
        
    producer.flush()
    print(f"Published {len(chunks)} chunks to call-segments for {call_id}", flush=True)


def consume():
    """Main Kafka consumer loop for processing call transcripts."""
    consumer = get_consumer()
    print(f"Consumer started on {KAFKA}. Listening for messages...", flush=True)
    for msg in consumer:
        try:
            tx = msg.value
            meta = tx.get("metadata", {})
            call_id, agent_id, customer_id = _resolve_ids(meta, tx)
            print(f"Processing call_id: {call_id} for Agent: {agent_id}", flush=True)
            segments = extract_segments(tx)
            _enrich_and_index(tx, meta, call_id, agent_id, customer_id, segments)
        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"Critical error processing message: {e}", flush=True)
            traceback.print_exc()
            with open("error_log.txt", "a") as f:
                f.write(f"Critical error: {e}\n")
                traceback.print_exc(file=f)


if __name__ == "__main__":
    consume()
