import uuid

def unique_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4()}"

def segmentation_payload() -> dict:
    return {"features": [25, 50000, 3]}

def ingestion_payload() -> dict:
    eid = unique_id("evt")
    return {"event_id": eid, "entity_id": "user-123", "payload": {"age": 25, "income": 50000, "score": 3}}
