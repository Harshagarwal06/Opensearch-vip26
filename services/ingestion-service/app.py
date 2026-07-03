# from fastapi import FastAPI, HTTPException
# from pydantic import BaseModel
# from typing import Any, Dict, List
# import uvicorn
# from config import PORT
# from kafka_producer import publish_call, publish_batch
# from utils.logger import get_logger
# logger = get_logger()
# app = FastAPI()
# 
# class SingleCall(BaseModel):
#     payload: Dict[str, Any]
# 
# class BatchCall(BaseModel):
#     payloads: List[Dict[str, Any]]
# 
# def validate_call(doc: dict):
#     if 'plainTextTime' not in doc:
#         raise HTTPException(status_code=400, detail='missing plainTextTime')
#     if 'verbatims' not in doc.get('plainTextTime', {}):
#         raise HTTPException(status_code=400, detail='missing plainTextTime.verbatims')
# 
# @app.post('/ingest/call')
# def ingest_call(req: SingleCall):
#     validate_call(req.payload)
#     publish_call(req.payload)
#     cid = req.payload.get('metadata', {}).get('ContactID') or req.payload.get('call_id')
#     logger.info('single_call_ingested', extra={'event':'single_call_ingested','call_id':cid})
#     return {'status':'queued','count':1,'call_id':cid}
# 
# @app.post('/ingest/batch')
# def ingest_batch(req: BatchCall):
#     if not req.payloads:
#         raise HTTPException(status_code=400, detail='payloads cannot be empty')
#     for doc in req.payloads:
#         validate_call(doc)
#     publish_batch(req.payloads)
#     logger.info('batch_ingested', extra={'event':'batch_ingested'})
#     return {'status':'queued','count':len(req.payloads)}
# 
# @app.get('/health')
# def health():
#     return {'status':'ok'}
# 
# if __name__ == '__main__':
#     uvicorn.run(app, host='0.0.0.0', port=PORT)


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
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "kafka:9092")
try:
    producer = KafkaProducer(
        bootstrap_servers=[KAFKA_BROKER],
        value_serializer=lambda v: json.dumps(v).encode("utf-8")
    )
except Exception as e:
    print(f"Warning: Failed to connect to Kafka at {KAFKA_BROKER}: {e}")
    producer = None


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
        if producer:
            producer.send("call-transcripts", value=payload)
            producer.flush()
        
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



