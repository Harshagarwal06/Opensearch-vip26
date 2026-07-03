from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent

def load(name):
    return json.loads((ROOT / "avsc" / name).read_text())

def required(schema):
    return [f["name"] for f in schema["fields"] if "default" not in f]

def validate_required(schema, payload):
    missing = [x for x in required(schema) if x not in payload]
    if missing:
        raise ValueError(f"missing required fields: {missing}")

sample = {"tenant_id":"tenantA", "call_id":"call1", "segment_id":"seg1", "text":"hello", "sentiment_score":0.1}
validate_required(load("enriched_segment.avsc"), sample)
print("kafka_avsc_validation=OK")
