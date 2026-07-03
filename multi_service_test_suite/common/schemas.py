SEGMENT_REQUEST = {"features": [25, 50000, 3]}
BATCH_SEGMENT_REQUEST = {
    "records": [
        {"id": "u1", "features": [25, 50000, 3]},
        {"id": "u2", "features": [42, 110000, 8]},
    ]
}
FEATURE_REQUEST = {"entity_id": "user-123", "feature_names": ["age", "income", "score"]}
INGESTION_EVENT = {"event_id": "evt-123", "entity_id": "user-123", "payload": {"age": 25, "income": 50000, "score": 3}}
REALTIME_ML_REQUEST = {"entity_id": "user-123", "features": [25, 50000, 3]}
LLM_REQUEST = {"prompt": "Summarize customer segment risk in one sentence.", "context": {"segment_id": 1}}
INTELLIGENCE_REQUEST = {"entity_id": "user-123", "signals": {"segment_id": 1, "score": 0.82}}
ANALYTICS_EVENT = {"event_name": "segmentation_completed", "attributes": {"segment_id": 1}}
