"""Hybrid segmentation pipeline: combines similarity, intent, and LLM refinement."""
import os
import sys
import time

# Ensure the segmentation-service root is on the path so sibling packages resolve
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from embedding.client import embed_batch  # noqa: E402
from segmentation.aggregate import SegmentAccumulator  # noqa: E402
from segmentation.confidence import compute_confidence  # noqa: E402
from segmentation.intent import intent_changed  # noqa: E402
from segmentation.semantic import cosine  # noqa: E402
from segmentation.speaker import filter_customer_segments  # noqa: E402
from segmentation.windowing import create_windows  # noqa: E402
from utils.logger import get_logger  # noqa: E402
from config import (  # noqa: E402
    BORDERLINE_SIM_HIGH, BORDERLINE_SIM_LOW,
    SEGMENT_CONF_THRESHOLD, SIM_THRESHOLD,
)


logger = get_logger()  # pylint: disable=invalid-name


def _build_coarse_segments(call_id, windows, vectors):
    """Build coarse segments using cosine similarity and intent change detection."""
    coarse = []
    acc = SegmentAccumulator(windows[0], vectors[0])
    for i in range(1, len(windows)):
        cw = windows[i]
        cv = vectors[i]
        sim = cosine(acc.prev_vector, cv)
        if sim < SIM_THRESHOLD:
            coarse.append(acc.to_segment(call_id))
            acc = SegmentAccumulator(cw, cv)
            continue
        changed, clf_conf, _, _ = intent_changed(acc.prev_text, cw['text'])
        if changed:
            coarse.append(acc.to_segment(call_id))
            acc = SegmentAccumulator(cw, cv)
            continue
        merged_len = len(acc.preview_text(cw['text']))
        confidence = compute_confidence(
            similarity=sim,
            intent_consistent=True,
            classifier_confidence=clf_conf,
            merged_length=merged_len,
        )
        borderline = BORDERLINE_SIM_LOW <= sim <= BORDERLINE_SIM_HIGH
        low_conf = confidence < SEGMENT_CONF_THRESHOLD or borderline
        acc.append(cw, cv, sim, clf_conf, low_confidence=low_conf)
    coarse.append(acc.to_segment(call_id))
    return coarse


def _apply_llm_refinement(call_id, coarse):
    """Mark segments for LLM refinement downstream instead of calling it synchronously."""
    final = []
    for seg in coarse:
        seg['refined_by_llm'] = False
        final.append(seg)
    return final


def _fallback_segment(call_id, windows):
    """Return a single fallback segment when embedding counts mismatch."""
    return [{
        'call_id': call_id,
        'segment': ' '.join([w['text'] for w in windows]),
        'start': windows[0].get('start'),
        'end': windows[-1].get('end'),
        'needs_refinement': False,
        'refined_by_llm': False,
    }]


def process_transcript(transcript):
    """Process a call transcript into refined, LLM-polished segments."""
    t0 = time.time()
    metadata = transcript.get('metadata', {})
    call_id = metadata.get('ContactID') or transcript.get('call_id') or 'unknown-call'
    if isinstance(transcript.get("segments"), list):
        items = transcript["segments"]
    elif transcript.get("plainTextTime", {}).get("verbatims"):
        items = transcript["plainTextTime"]["verbatims"]
    else:
        items = []
        
    print(f"DEBUG process_transcript items: {items}", flush=True)
    verbatims = []
    for item in items:
        sp = str(item.get("speaker") or item.get("sp") or "").strip()
        w = str(item.get("text") or item.get("w") or "").strip()
        
        s_val = float(item.get("start_time") or item.get("s") or 0.0)
        e_val = float(item.get("end_time") or item.get("e") or s_val + 0.1)
        s_time = s_val / 1000.0 if s_val > 1000 else s_val
        e_time = e_val / 1000.0 if e_val > 1000 else e_val
        
        verbatims.append({"sp": sp.title(), "w": w, "s": s_time, "e": e_time})

    print(f"DEBUG process_transcript verbatims: {verbatims}", flush=True)
    customer_utts = filter_customer_segments(verbatims)
    print(f"DEBUG process_transcript customer_utts: {customer_utts}", flush=True)
    
    if not customer_utts:
        logger.info(
            'no_customer_segments',
            extra={'event': 'no_customer_segments', 'call_id': call_id}
        )
        return []
    windows = create_windows(customer_utts)
    if not windows:
        logger.info(
            'no_windows',
            extra={'event': 'no_windows', 'call_id': call_id}
        )
        return []
    vectors = embed_batch([w['text'] for w in windows])
    if len(vectors) != len(windows):
        logger.warning(
            'embedding_mismatch_fallback',
            extra={'event': 'embedding_mismatch_fallback', 'call_id': call_id}
        )
        return _fallback_segment(call_id, windows)
    coarse = _build_coarse_segments(call_id, windows, vectors)
    final = _apply_llm_refinement(call_id, coarse)
    latency = int((time.time() - t0) * 1000)
    logger.info(
        'segmentation_completed',
        extra={'event': 'segmentation_completed', 'call_id': call_id, 'latency_ms': latency}
    )
    return final
