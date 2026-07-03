import requests
import json
import numpy as np

EMBED_URL = "http://localhost:8005/embed"
OS_URL = "http://localhost:9200/speech_transcripts_nested/_search"

def test_query(query):
    print(f"\nTesting Query: {query}")
    # Get vector
    resp = requests.post(EMBED_URL, json={"text": query, "tenant": "default"})
    vector = resp.json()["vector"]
    
    # OS Search
    body = {
        "size": 3,
        "query": {
            "nested": {
                "path": "chunks",
                "query": {
                    "knn": {
                        "chunks.embedding": {
                            "vector": vector,
                            "k": 5
                        }
                    }
                },
                "inner_hits": {"size": 3}
            }
        }
    }
    
    resp = requests.post(OS_URL, json=body)
    hits = resp.json().get("hits", {}).get("hits", [])
    
    if not hits:
        print("No hits found in OpenSearch.")
        return

    for hit in hits:
        print(f"Call ID: {hit['_source']['call_id']}")
        inner_hits = hit.get("inner_hits", {}).get("chunks", {}).get("hits", {}).get("hits", [])
        for ih in inner_hits:
            score = ih["_score"]
            text = ih["_source"]["text"]
            print(f"  Score: {score:.4f} | Text: {text[:80]}...")

if __name__ == "__main__":
    test_query("angry")
    test_query("billing")
