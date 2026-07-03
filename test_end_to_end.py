import urllib.request
import json
import time
import subprocess
import uuid

print("Restarting intelligence-service to apply volume mount...")
subprocess.run(["docker-compose", "up", "-d", "intelligence-service"])

print("Waiting 10 seconds for service to restart...")
time.sleep(10)

call_id = f"test_call_{uuid.uuid4().hex[:8]}"

payload = {
    "call_id": call_id,
    "agent_id": "Agent_Rob",
    "customer_id": "Unknown",
    "call_date": "2026-07-02",
    "segments": [
        {
            "speaker": "Agent",
            "text": "GOOD MORNING THANK YOU FOR CALLING SUPPORT",
            "start_time": 0.0,
            "end_time": 2.0
        },
        {
            "speaker": "Customer",
            "text": "Hi my system is not working it keeps giving me an error message",
            "start_time": 2.0,
            "end_time": 7.0
        },
        {
            "speaker": "Agent",
            "text": "Alright we will check that for you",
            "start_time": 7.0,
            "end_time": 10.0
        }
    ]
}

print(f"Ingesting new test call: {call_id}")
req = urllib.request.Request(
    "http://localhost:8010/ingest", 
    data=json.dumps(payload).encode('utf-8'),
    headers={'Content-Type': 'application/json'},
    method='POST'
)
try:
    res = urllib.request.urlopen(req)
    print("Ingestion response:", res.read().decode())
except Exception as e:
    print("Ingestion failed:", e)

print("Waiting 15 seconds for the pipeline to process...")
for i in range(15):
    print(".", end="", flush=True)
    time.sleep(1)
print()

print("Querying OpenSearch for the new call...")
os_req = urllib.request.Request(
    f"http://localhost:9200/speech_transcripts_nested/_doc/{call_id}",
    method='GET'
)
try:
    os_res = urllib.request.urlopen(os_req)
    os_data = json.loads(os_res.read().decode())
    print("\n--- OpenSearch Document ---")
    source = os_data.get("_source", {})
    print("Call ID:", source.get("call_id"))
    chunks = source.get("chunks", [])
    if not chunks:
        print("WARNING: chunks array is missing or empty!")
    else:
        print(f"SUCCESS: Found {len(chunks)} chunk(s)!")
        for c in chunks:
            print(f"  Chunk Segment: {c.get('segment')}")
            emb = c.get('embedding')
            print(f"  Embedding present: {bool(emb)} (Length: {len(emb) if emb else 0})")
            print(f"  Cluster ID: {c.get('cluster_id')}")
            print(f"  Sentiment: {c.get('sentiment')}")
            
except Exception as e:
    print("OpenSearch query failed:", e)
