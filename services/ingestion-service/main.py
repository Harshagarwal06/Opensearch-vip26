import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from typing import List 
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from schemas import CallDocument
from transform import transform_to_speechcall
from opensearch_indexer import OpenSearchIndexer
from parser import parse_uploaded_file, parse_json_transcript_to_call_doc


import shutil
import os
import json
from kafka import KafkaProducer

app = FastAPI(title="Speech Data Ingestion Service")

# Kafka Producer Setup
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "localhost:9092")
producer = None

def get_producer():
    global producer
    if producer is None:
        try:
            producer = KafkaProducer(
                bootstrap_servers=[KAFKA_BROKER],
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                request_timeout_ms=5000,
                reconnect_backoff_ms=1000,
                max_block_ms=5000
            )
        except Exception as e:
            print(f"Warning: Failed to connect to Kafka at {KAFKA_BROKER}: {e}")
    return producer


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

indexer = None

def get_indexer():
    global indexer
    if indexer is None:
        try:
            indexer = OpenSearchIndexer()
        except Exception as e:
            print(f"Error initializing OpenSearch indexer: {e}")
    return indexer

@app.on_event("startup")
async def startup_event():
    get_indexer()

@app.get("/health")
async def health_check():
    current_indexer = get_indexer()
    return {"status": "healthy" if current_indexer else "unhealthy"}

@app.post("/ingest")
async def ingest_raw_data(payload: dict):
    """
    Ingests raw parsed call data, publishes to Kafka for processing.
    """
    try:
        # Publish to Kafka
        prod = get_producer()
        if prod:
            prod.send("call-transcripts", value=payload)
            prod.flush()
        
        return {
            "status": "success", 
            "message": "Successfully queued payload to Kafka"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ingest/bulk")
async def ingest_raw_data_bulk(docs: List[dict]):
    """
    Ingests multiple raw parsed call documents in one request.
    """
    if not docs:
        raise HTTPException(status_code=400, detail="Request body must contain at least one transcript")

    try:
        # current_indexer = get_indexer()
        # if not current_indexer:
        #     raise HTTPException(status_code=503, detail="OpenSearch indexer not connected")

        results = []
        for idx, payload in enumerate(docs):
            if not isinstance(payload, dict):
                raise HTTPException(status_code=400, detail=f"Item {idx + 1} is not a valid JSON object")

            # if {"call_id", "agent_id", "customer_id", "call_date"}.issubset(payload.keys()):
            #     doc = CallDocument(**payload)
            # else:
            #     doc = parse_json_transcript_to_call_doc(payload, fallback_call_id=f"bulk_{idx + 1}")

            # # Enrich with new pipeline
            # full_text = "\n".join([f"{seg.speaker}: {seg.text}" for seg in doc.segments])
            # enrich_res = enrich_call_transcript(full_text)
            # 
            # doc.overall_sentiment = enrich_res["sentiment"]
            # doc.primary_intent = enrich_res["intent"]
            # doc.primary_topic = enrich_res["topic"]
            # doc.entities = enrich_res["entities"]
            # doc.compliance_flags = enrich_res["compliance"]["types"]
            # doc.qa_score = enrich_res["qa_score"] * 100.0
            # doc.frustration_level = enrich_res["frustration"]

            # transformed_data = transform_to_speechcall(doc)
            # res = current_indexer.index_document(doc.call_id, transformed_data, clean_doc=doc.dict())
            
            # Publish to Kafka
            if producer:
                producer.send("call-transcripts", value=payload)
            
            results.append({
                "status": "queued_to_kafka"
            })
            
        if producer:
            producer.flush()

        return {
            "status": "success",
            "message": f"Successfully queued {len(results)} transcripts to Kafka",
            "results": results,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ingest/upload")
async def upload_file(file: UploadFile = File(...)):
    """
    Parses an uploaded transcript file (.json or .txt) and queues it to Kafka.
    """
    try:
        content = await file.read()
        doc = parse_uploaded_file(file.filename, content)
        
        # The consumer expects the raw payload or a dict with "segments"
        payload = doc.dict()
        
        prod = get_producer()
        if prod:
            prod.send("call-transcripts", value=payload)
            prod.flush()
            
        return {
            "status": "success",
            "message": f"Successfully parsed and queued {file.filename} to Kafka"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
