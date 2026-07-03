import requests
import json
import time

URL = "http://localhost:8010/ingest"

# Constructing a payload based on the user's report
# Note: I'll focus on the part that should trigger Technical Issue and Medium/High Frustration
payload = {
    "call_id": "test-user-report-001",
    "metadata": {
        "ContactID": "2026060504344094000693841985500100",
        "CallDate": "2026-06-05",
        "AgentID": "Rob",
        "CustomerID": "Account2026"
    },
    "segments": [
        {"sp": "Agent", "w": "GOOD MORNING THANK YOU FOR CALLING VERINT THIS IS ROB SPEAKING HOW MAY I HELP YOU", "s": 0.6, "e": 3.54},
        {"sp": "Customer", "w": "HEY ROB I HAVE A TICKET NUMBER", "s": 4.5, "e": 6.2},
        {"sp": "Customer", "w": "TWO TWO THREE FOUR FOUR ONE THREE", "s": 7.37, "e": 10.42},
        {"sp": "Agent", "w": "TWO THREE FOUR FOUR ONE THREE", "s": 11.97, "e": 13.37},
        {"sp": "Customer", "w": "YEAH", "s": 13.8, "e": 14.0},
        {"sp": "Customer", "w": "still the same issue please fix it why is this happening", "s": 96.72, "e": 97.54}
    ]
}

print("Ingesting test-user-report-001...")
res = requests.post(URL, json=payload)
print(f"Status: {res.status_code}, Response: {res.text}")

print("Waiting 15 seconds for processing...")
time.sleep(15)

# Search for the result
SEARCH_URL = "http://localhost:9200/speech_transcripts_nested/_search?q=call_id:test-user-report-001"
res = requests.get(SEARCH_URL)
if res.status_code == 200:
    hits = res.json().get("hits", {}).get("hits", [])
    if hits:
        source = hits[0]["_source"]
        print("\n--- RESULTS ---")
        print(f"Call ID: {source.get('call_id')}")
        print(f"Intent:  {source.get('primary_intent')}")
        print(f"Topic:   {source.get('primary_topic')}")
        print(f"Sentiment: {source.get('overall_sentiment')}")
        print(f"Frustration: {source.get('frustration_level')}")
    else:
        print("No results found yet.")
else:
    print(f"Search failed: {res.status_code}")
