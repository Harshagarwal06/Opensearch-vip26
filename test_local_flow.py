import requests
import json
import time

API_URL = "http://localhost:9000/api/ingest" # api-gateway
INGEST_URL = "http://localhost:8010/ingest" # direct ingestion-service

test_call = {
    "call_id": "test-local-001",
    "agent_id": "agent_alpha",
    "customer_id": "cust_beta",
    "call_date": "2026-06-23",
    "segments": [
        {
            "speaker": "agent",
            "start_time": 0.0,
            "end_time": 5.0,
            "text": "Hello, how can I help you with your billing issue today?"
        },
        {
            "speaker": "customer",
            "start_time": 6.0,
            "end_time": 10.0,
            "text": "I am frustrated because I was charged twice for my subscription."
        }
    ]
}

def test_ingestion():
    print(f"Sending test call to {INGEST_URL}...")
    try:
        response = requests.post(INGEST_URL, json=test_call)
        print(f"Response: {response.status_code} - {response.json()}")
        
        print("\nWaiting for processing (10 seconds)...")
        time.sleep(10)
        
        print("Checking OpenSearch for processed document...")
        os_query = "http://localhost:9200/speech_transcripts_nested/_search"
        os_res = requests.get(os_query)
        if os_res.status_code == 200:
            hits = os_res.json().get("hits", {}).get("hits", [])
            if hits:
                print(f"✅ Success! Found {len(hits)} documents in OpenSearch (nested).")
                # Look for our test-local-001
                test_doc = next((h for h in hits if h["_source"]["call_id"] == "test-local-001"), None)
                if test_doc:
                    print("Found test document:")
                    print(json.dumps(test_doc["_source"], indent=2))
                else:
                    print("Test document 'test-local-001' not found in result hits.")
            else:
                print("❌ No documents found in OpenSearch yet.")
        else:
            print(f"❌ Failed to query OpenSearch: {os_res.status_code}")
            
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    test_ingestion()
