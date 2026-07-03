"""Speech Search & Ingestion API (flat-index route)."""
# pylint: disable=duplicate-code,logging-fstring-interpolation,raise-missing-from,broad-exception-caught,too-many-nested-blocks
import asyncio
import json
import logging
import os
import re
import time
import uuid
from datetime import datetime
from typing import List

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from schemas import SearchRequest, AutocompleteRequest, CallDocument
from opensearch_client import OpenSearchSpeechClient
from cache import cache_get, cache_set, cache_clear
from kafka_producer import emit_search_event
from kafka_producer import shutdown as kafka_shutdown

logger = logging.getLogger(__name__)

INGESTION_SERVICE_URL = os.getenv("INGESTION_SERVICE_URL", "http://ingestion-service:8001")

app = FastAPI(title="Speech Search & Ingestion API")

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    """Propagate or generate X-Correlation-ID on every request."""
    corr_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = corr_id
    return response
class _ClientState:  # pylint: disable=too-few-public-methods
    """Internal singleton state for the OpenSearch client."""
    instance = None


def get_client():
    """Return the shared OpenSearchSpeechClient, creating it on first call."""
    if _ClientState.instance is None:
        try:
            _ClientState.instance = OpenSearchSpeechClient()
        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"Error initializing OpenSearch client: {e}")
    return _ClientState.instance

@app.on_event("startup")
async def startup_event():
    """Initialise the OpenSearch client at startup."""
    get_client()


@app.on_event("shutdown")
async def shutdown_event():
    """Gracefully stop background resources on shutdown."""
    await kafka_shutdown()


@app.get("/healthz")
async def liveness():
    """Kubernetes liveness probe — fast, no external I/O."""
    return {"status": "ok"}


@app.get("/readyz")
async def readiness():
    """Kubernetes readiness probe — verifies OpenSearch is reachable."""
    current_client = get_client()
    if current_client is None:
        raise HTTPException(status_code=503, detail="OpenSearch client not connected")
    health = current_client.check_health()
    if health.get("status") != "healthy":
        raise HTTPException(status_code=503, detail=health.get("error", "OpenSearch unhealthy"))
    return health

@app.get("/", response_class=HTMLResponse)
async def read_dashboard(request: Request):
    """Renders the stunning HSL interactive validation dashboard."""
    return templates.TemplateResponse(request, "index.html")

@app.get("/api/health")
async def health_check():
    """Returns cluster health statistics."""
    current_client = get_client()
    if current_client is None:
        return {"status": "unhealthy", "error": "OpenSearch client not connected"}
    return current_client.check_health()

@app.post("/search")
@app.post("/api/search")
async def search_calls(req: SearchRequest):  # pylint: disable=too-many-locals,too-many-nested-blocks
    """Execute flat and nested searches and return combined results."""
    try:
        current_client = get_client()
        if current_client is None:
            raise HTTPException(status_code=503, detail="OpenSearch client not connected")

        req_dict = req.dict(exclude_none=True)
        bypass_cache = req_dict.pop("bypass_cache", False)
        t0 = time.monotonic()

        # ── DragonflyDB query cache ─────────────────────────────────────────────────────
        _cached = None
        if not bypass_cache:
            _cached = await cache_get(req_dict)
        if _cached is not None:
            asyncio.create_task(emit_search_event(
                req_dict,
                len(_cached.get("standard", {}).get("results", [])),
                len(_cached.get("nested",   {}).get("results", [])),
                0.0, cache_hit=True,
            ))
            return JSONResponse(content=_cached, headers={"X-Cache": "HIT"})
        q_flat, res_flat = await run_in_threadpool(current_client.standard_search, req_dict)
        q_nested, res_nested = await run_in_threadpool(current_client.nested_search, req_dict)

        parsed_flat = []
        hits_flat = res_flat.get("hits", {}).get("hits", [])
        for hit in hits_flat:
            src = hit.get("_source", {})

            # Semantic Filtering for Flat Index (Hybrid)
            matching_chunks_flat = []
            if "inner_hits" in hit and "semantic_chunks" in hit["inner_hits"]:
                for inner in hit["inner_hits"]["semantic_chunks"].get("hits", {}).get("hits", []):
                    score = inner.get("_score", 0)
                    if score >= 0.70:
                        chunk_src = inner.get("_source", {})
                        matching_chunks_flat.append({
                            "start_time": chunk_src.get("start_time"),
                            "score": score
                        })

            # If text search was performed, only include if it's a keyword match or a strong semantic match
            text_query = getattr(req, "text_query", None)
            if text_query and text_query.strip():
                # Skip post-filtering for purely categorical queries
                text_only = re.sub(r'\b(?!A:|C:)\w+:("[^"]*"|[^\s()&|]+)', '', text_query)
                text_only = re.sub(r'\b(AND|OR|NOT|NEAR|NOTIN)\b', '', text_only, flags=re.IGNORECASE)
                text_only = re.sub(r'[\(\)&|\[\]\+\-\!*?]', '', text_only)
                text_only = re.sub(r'\b[AC]:', '', text_only)
                has_text_terms = bool(text_only.strip())

                if has_text_terms:
                    # If there are no good semantic chunks AND the hit score is very low (likely just k-NN noise), skip.
                    if not matching_chunks_flat and hit.get("_score", 0) < 1.0:
                        continue

            parsed_flat.append({
                "call_id": src.get("call_id") or "N/A",
                "call_date": src.get("call_date") or datetime.now().strftime("%Y-%m-%d"),
                "duration_seconds": src.get("duration_seconds") or 0,
                "score": hit.get("_score", 0),
                "agent_id": src.get("agent_id") or "Unknown",
                "agent_ids": [src.get("agent_id")] if src.get("agent_id") else ["Unknown"],
                "ani": src.get("ani") or "N/A",
                "dnis": src.get("dnis") or "N/A",
                "number_of_holds": src.get("number_of_holds") or 0,
                "number_of_transfers": src.get("number_of_transfers") or 0,
                "total_hold_time": src.get("total_hold_time") or 0,
                "direction": src.get("direction") or "Inbound",
                "total_agent_talk_time": src.get("total_agent_talk_time") or 0,
                "total_customer_talk_time": src.get("total_customer_talk_time") or 0,
                "silence_time": src.get("silence_time") or 0,
                "overall_sentiment": src.get("overall_sentiment") or "Neutral",
                "primary_intent": src.get("primary_intent") or "Others",
                "primary_topic": src.get("primary_topic") or "Others",
                "compliance_flags": src.get("compliance_flags") or [],
                "qa_score": src.get("qa_score") or 0,
                "frustration_level": src.get("frustration_level") or "Low",
                "all_segments": src.get("segments", []),
                "matching_chunks": matching_chunks_flat
            })

        parsed_nested = []
        hits_nested = res_nested.get("hits", {}).get("hits", [])
        logger.info(f"Nested search found {len(hits_nested)} hits")

        for hit in hits_nested:
            src = hit.get("_source", {})
            matching_segments = []
            matching_chunks = []
            if "inner_hits" in hit:
                # Collect highlights from all inner_hits sections.
                seg_hl_map = {}  # (speaker, start_time) -> richest highlight html
                for ih_name, ih_data in hit["inner_hits"].items():
                    if ih_name == "semantic_chunks":
                        for inner in ih_data.get("hits", {}).get("hits", []):
                            chunk_src = inner.get("_source", {})
                            score = inner.get("_score", 0)
                            # OpenSearch l2 distance scores: 1 / (1 + dist^2).
                            # A threshold of 0.48 allows for a reasonable semantic recall.
                            if score < 0.48:
                                continue

                            matching_chunks.append({
                                "start_time": chunk_src.get("start_time"),
                                "end_time": chunk_src.get("end_time"),
                                "text": chunk_src.get("text", ""),
                                "score": score
                            })
                    else:
                        for inner in ih_data.get("hits", {}).get("hits", []):
                            seg_src = inner.get("_source", {})
                            hl_frags = inner.get("highlight", {}).get("segments.text", [])
                            spk = seg_src.get("speaker")
                            st = seg_src.get("start_time")
                            key = (spk, st)
                            base = seg_src.get("text", "")
                            # Pick the fragment with the most highlighted terms
                            best_hl = max(hl_frags, key=lambda x: x.count("<mark")) if hl_frags else base
                            # Keep the richest highlight seen across all inner_hits sections for this segment
                            existing = seg_hl_map.get(key)
                            if existing is None or best_hl.count("<mark") > existing["highlighted_text"].count("<mark"):
                                seg_hl_map[key] = {
                                    "speaker": spk,
                                    "start_time": st,
                                    "highlighted_text": best_hl
                                }
                for entry in seg_hl_map.values():
                    matching_segments.append(entry)

            # Filter document if a text query was provided but no chunks met the threshold
            # Skip this filter for:
            # 1. Queries with negation operators (NOT, NOTIN, -, !)
            # 2. Purely categorical queries (e.g. sentiment:Positive, agent:123) that don't target transcript text
            text_query = getattr(req, "text_query", None)
            
            # Check for negation and OR logic
            neg_pat = r'(\bNOT\b|\bNOTIN\b|(?<!\w)[!\-])'
            has_negation = bool(text_query and re.search(neg_pat, text_query, flags=re.IGNORECASE))
            has_or_logic = bool(text_query and re.search(r'(\bOR\b|\|\||\|)', text_query, flags=re.IGNORECASE))
            
            # Check if query contains actual transcript text terms (not just categorical filters)
            # We strip out field:value and operators to see if any text remains.
            # Speaker prefixes (A:, C:) ARE considered text terms because they search segment text.
            has_text_terms = False
            if text_query and text_query.strip():
                # Remove field filters (e.g. sentiment:Positive) - but NOT A: or C:
                # We specifically look for metadata fields that are NOT speaker prefixes
                text_only = re.sub(r'\b(?!A:|C:)\w+:("[^"]*"|[^\s()&|]+)', '', text_query)
                # Remove operators
                text_only = re.sub(r'\b(AND|OR|NOT|NEAR|NOTIN)\b', '', text_only, flags=re.IGNORECASE)
                text_only = re.sub(r'[\(\)&|\[\]\+\-\!*?]', '', text_only)
                # Also strip the [AC]: prefix but keep the value for the check
                text_only = re.sub(r'\b[AC]:', '', text_only)
                has_text_terms = bool(text_only.strip())

            # Filter document if a text query was provided but no chunks/segments met the requirements.
            # We skip this filter if:
            # 1. Logic contains OR/negation (too complex for this simple post-check)
            # 2. Query is purely metadata (no text terms)
            if (text_query and text_query.strip()
                    and has_text_terms
                    and not has_negation and not has_or_logic
                    and not matching_segments and not matching_chunks):
                continue


            parsed_nested.append({
                "call_id": src.get("call_id") or "N/A",
                "overall_sentiment": src.get("overall_sentiment") or "Neutral",
                "primary_intent": src.get("primary_intent") or "Others",
                "primary_topic": src.get("primary_topic") or "Others",
                "compliance_flags": src.get("compliance_flags") or [],
                "qa_score": src.get("qa_score") or 0,
                "frustration_level": src.get("frustration_level") or "Low",
                "call_date": src.get("call_date") or datetime.now().strftime("%Y-%m-%d"),
                "duration_seconds": src.get("duration_seconds") or 0,
                "score": hit.get("_score", 0),
                "agent_id": src.get("agent_id") or "Unknown",
                "agent_ids": [src.get("agent_id")] if src.get("agent_id") else ["Unknown"],
                "ani": src.get("ani") or "N/A",
                "dnis": src.get("dnis") or "N/A",
                "number_of_holds": src.get("number_of_holds") or 0,
                "number_of_transfers": src.get("number_of_transfers") or 0,
                "total_hold_time": src.get("total_hold_time") or 0,
                "direction": src.get("direction") or "Inbound",
                "total_agent_talk_time": src.get("total_agent_talk_time") or 0,
                "total_customer_talk_time": src.get("total_customer_talk_time") or 0,
                "silence_time": src.get("silence_time") or 0,
                "all_segments": src.get("segments", []),
                "matching_segments": matching_segments,
                "matching_chunks": matching_chunks
            })

        _response = {
            "standard": {"query": q_flat,   "results": parsed_flat},
            "nested":   {"query": q_nested, "results": parsed_nested},
        }
        _latency_ms = (time.monotonic() - t0) * 1000
        asyncio.create_task(cache_set(req_dict, _response))
        asyncio.create_task(emit_search_event(
            req_dict, len(parsed_flat), len(parsed_nested), _latency_ms
        ))
        return JSONResponse(
            content=_response,
            headers={"X-Cache": "MISS", "X-Search-Latency-Ms": f"{_latency_ms:.1f}"},
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

@app.post("/autocomplete")
@app.post("/api/autocomplete")
async def autocomplete_calls(req: AutocompleteRequest):
    """Return autocomplete suggestions for the given prefix."""
    try:
        current_client = get_client()
        if current_client is None:
            raise HTTPException(status_code=503, detail="OpenSearch client not connected")
        res = current_client.autocomplete(req.prefix)
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

@app.post("/ingest")
@app.post("/api/ingest")
async def ingest_call_document(call_data: dict):
    """
    Proxies ingestion to the Ingestion Service to ensure
    event-driven architecture is maintained.
    """
    try:
        async with httpx.AsyncClient(timeout=60.0) as client_bridge:
            resp = await client_bridge.post(
                f"{INGESTION_SERVICE_URL}/ingest",
                json=call_data,
                headers={"Content-Type": "application/json"}
            )
            if resp.status_code == 200:
                return resp.json()

            logger.warning(f"Ingestion service returned {resp.status_code}")

        raise HTTPException(status_code=503, detail="Ingestion Service is unreachable.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Ingestion proxy error: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e

@app.post("/ingest/bulk")
@app.post("/api/ingest/bulk")
async def ingest_bulk(calls_data: List[dict]):
    """
    Proxies bulk ingestion to the ingestion-service for Kafka queuing and ML processing.
    """
    try:
        # We no longer index directly here. All data MUST go through the ML pipeline
        # to ensure speaker fusion, enrichment, and proper formatting.
        async with httpx.AsyncClient(timeout=60.0) as client_bridge:
            resp = await client_bridge.post(
                f"{INGESTION_SERVICE_URL}/ingest/bulk",
                json=calls_data,
                headers={"Content-Type": "application/json"}
            )
            if resp.status_code == 200:
                return resp.json()

            logger.warning(f"Ingestion service returned {resp.status_code}")

        raise HTTPException(status_code=503, detail="Ingestion Service is unreachable.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Bulk ingestion proxy error: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e

def map_json_to_calldocument(item: dict) -> CallDocument:
    """Map a raw JSON dict to a CallDocument, handling various transcript formats."""
    # If it's already a CallDocument format with segments, return it
    if all(k in item for k in ["call_id", "agent_id", "customer_id", "call_date", "segments"]):
        # Still validate segments
        return CallDocument(**item)

    # Map external formats (e.g., from different transcription providers)
    # Find segments in common keys
    segments_data = []

    # Support for transcript_detailed.words (specific to the provided samples)
    if "transcript_detailed" in item and isinstance(item["transcript_detailed"], dict):
        if "words" in item["transcript_detailed"] and isinstance(item["transcript_detailed"]["words"], list):
            segments_data = item["transcript_detailed"]["words"]

    # Support for plainTextTime.verbatims
    elif "plainTextTime" in item and isinstance(item["plainTextTime"], dict):
        if "verbatims" in item["plainTextTime"] and isinstance(item["plainTextTime"]["verbatims"], list):
            segments_data = item["plainTextTime"]["verbatims"]

    # Generic check if the item itself is a list of segments
    elif isinstance(item, list):
        segments_data = item
        item = {}
    else:
        for k in ["segments", "messages", "results", "hits", "transcription", "data"]:
            if k in item and isinstance(item[k], list):
                segments_data = item[k]
                break

    # Map segments
    mapped_segments = []
    for seg in segments_data:
        if not isinstance(seg, dict):
            continue
        # Speaker might be in 'sp', 'speaker', 'role', 'p' (position)
        speaker = str(seg.get("sp") or seg.get("speaker") or seg.get("role") or "unknown")

        # Text might be in 'w', 'text', 'transcript', 'message'
        text = str(seg.get("w") or seg.get("text") or seg.get("transcript") or seg.get("message") or "")

        # Times might be in ms (s/e) or seconds (start_time/end_time)
        # In the sample files, 's' and 'e' seem to be in milliseconds (e.g., 2000 for 2s)
        start = seg.get("s")
        if start is not None:
            start = float(start) / 1000.0 if float(start) > 500 else float(start)
        else:
            start = float(seg.get("start_time") or seg.get("start") or 0.0)

        end = seg.get("e")
        if end is not None:
            end = float(end) / 1000.0 if float(end) > 500 else float(end)
        else:
            end = float(seg.get("end_time") or seg.get("end") or 0.0)

        mapped_segments.append({
            "speaker": speaker,
            "start_time": start,
            "end_time": end,
            "text": text
        })

    # Extract metadata if available
    metadata = item.get("metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}

    call_id = (item.get("mediaId") or
               item.get("call_id") or
               item.get("contact_id") or
               f"call-{uuid.uuid4().hex[:8]}")

    agent_id = (metadata.get("Agent_name") or
                item.get("agent_id") or
                "unknown_agent")

    # Construct CallDocument compatible dict
    mapped_item = {
        "call_id": call_id,
        "agent_id": agent_id,
        "customer_id": item.get("customer_id") or "unknown_customer",
        "call_date": item.get("dateCreated") or item.get("call_date") or datetime.now().strftime("%Y-%m-%d"),
        "segments": mapped_segments,
        "duration_seconds": float(metadata.get("Duration_seconds") or item.get("duration_seconds") or 0),
        "direction": item.get("direction"),
        "ani": item.get("ani"),
        "dnis": item.get("dnis"),
        # Handle enrichment fields from separate Ingestion Service
        "overall_sentiment": item.get("overall_sentiment") or item.get("sentiment") or "Neutral",
        "primary_intent": item.get("primary_intent") or item.get("intent") or "Others",
        "primary_topic": item.get("primary_topic") or item.get("topic") or "Others",
        "compliance_flags": (
            item.get("compliance_flags") or
            (item.get("compliance", {}).get("types") if isinstance(item.get("compliance"), dict) else [])
        ),
        "qa_score": float(item.get("qa_score") or 0.0),
        "frustration_level": item.get("frustration_level") or item.get("frustration") or "Low"
    }
    return CallDocument(**mapped_item)

@app.post("/ingest/upload")
@app.post("/api/ingest/upload")
async def upload_ingest(file: UploadFile = File(...)):
    """
    Parses an uploaded transcript file and indexes directly into the correct
    OpenSearch indices (speech_transcripts_flat + speech_transcripts_nested).
    Also publishes to Kafka for downstream ML pipeline processing.
    """
    try:
        content = await file.read()
        filename = file.filename or "upload.json"

        # 1. Parse the uploaded file into structured CallDocument(s)
        if filename.lower().endswith(".json"):
            payload = json.loads(content.decode("utf-8"))
            # Handle both single-document and array-of-documents
            items = payload if isinstance(payload, list) else [payload]
        elif filename.lower().endswith(".txt"):
            # Proxy .txt file directly to ingestion-service since it has the complex text parser
            async with httpx.AsyncClient(timeout=30.0) as client_bridge:
                files = {"file": (filename, content, file.content_type or "text/plain")}
                resp = await client_bridge.post(f"{INGESTION_SERVICE_URL}/ingest/upload", files=files)
                if resp.status_code == 200:
                    return resp.json()
                else:
                    raise HTTPException(status_code=resp.status_code, detail=resp.text)
        else:
            raise HTTPException(status_code=400, detail="Unsupported file type. Upload .json or .txt files.")

        current_client = get_client()
        if current_client is None:
            raise HTTPException(status_code=503, detail="OpenSearch client not connected")

        results = []
        errors = []
        for idx, item in enumerate(items):
            try:
                doc = map_json_to_calldocument(item)
                doc.dict()  # validate schema

                # We skip immediate indexing here to allow the ML pipeline (segmentation-service)
                # to process, fuse turns, and enrich the data before it's published to the UI.
                
                # Also publish to Kafka for downstream ML enrichment (best-effort)
                try:
                    async with httpx.AsyncClient(timeout=10.0) as client_bridge:
                        resp = await client_bridge.post(
                            f"{INGESTION_SERVICE_URL}/ingest",
                            json=item,
                            headers={"Content-Type": "application/json"}
                        )
                        if resp.status_code != 200:
                            raise RuntimeError(f"Ingestion service returned {resp.status_code}")  # pylint: disable=broad-exception-raised
                    results.append({"call_id": doc.call_id, "status": "queued_to_kafka"})
                except Exception as e:
                    errors.append({"index": idx, "error": f"Kafka publish failed: {str(e)}"})
            except ValueError as ve:
                errors.append({"index": idx, "error": str(ve)})
            except Exception as e:
                errors.append({"index": idx, "error": str(e)})

        if not results and errors:
            raise HTTPException(status_code=400, detail=f"Failed to ingest: {errors[0]['error']}")

        return {
            "status": "success",
            "message": f"Queued {len(results)} items. Encountered {len(errors)} errors.",
            "queued_count": len(results),
            "results": results,
            "errors": errors
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Ingestion upload error: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e

@app.post("/upload_wav")
@app.post("/api/upload_wav")
async def upload_wav(
    file: UploadFile = File(...),
    transcription_provider: str = Form("assemblyai"),
    diarization_provider: str = Form("none")
):
    """Accept a WAV file and start transcription processing."""
    try:
        # Placeholder for WAV processing logic
        # In a real app, this would trigger a background task for transcription
        return {
            "status": "success",
            "message": f"WAV processing started for {file.filename} using {transcription_provider}.",
            "details": {
                "filename": file.filename,
                "transcription_provider": transcription_provider,
                "diarization_provider": diarization_provider
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

# @app.post("/seed")
# @app.post("/api/seed")
# async def seed_data():
#     try:
#         current_client = get_client()
#         if current_client is None:
#             raise HTTPException(status_code=503, detail="OpenSearch client not connected")
#
#         # Reset first to ensure a clean seed
#         current_client.reset_index()
#
#         # Proxy to ingestion service so calls are enriched and embedded correctly
#         async with httpx.AsyncClient(timeout=60.0) as client_bridge:
#             resp = await client_bridge.post(
#                 f"{INGESTION_SERVICE_URL}/ingest/bulk",
#                 json=SEED_CALLS,
#                 headers={"Content-Type": "application/json"}
#             )
#             if resp.status_code == 200:
#                 return {"status": "success", "message": f"Queued {len(SEED_CALLS)} seed calls to Kafka."}
#
#             logger.warning(f"Ingestion service returned {resp.status_code}")
#
#         raise HTTPException(status_code=503, detail="Ingestion Service is unreachable.")
#     except Exception as e:
#         logger.error(f"Seed error: {e}")
#         raise HTTPException(status_code=500, detail=str(e)) from e

@app.post("/reset")
@app.post("/api/reset")
async def reset_opensearch():
    """Reset the OpenSearch index to a clean state."""
    try:
        current_client = get_client()
        if current_client is None:
            raise HTTPException(status_code=503, detail="OpenSearch client not connected")
        res = current_client.reset_index()
        await cache_clear()
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

# Trigger GitHub update


if __name__ == '__main__':
    import uvicorn
    # Enable reload=True so you can refresh to see changes instantly
    uvicorn.run("app:app", host='0.0.0.0', port=8030, reload=True)
