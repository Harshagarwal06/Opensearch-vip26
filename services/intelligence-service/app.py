import threading
import json
from kafka import KafkaConsumer
from opensearchpy import OpenSearch
from kafka_layer.consumer import create_consumer
from kafka_layer.producer import send
from router.decision_engine import decide
from config import OUTPUT_TOPIC, KAFKA_BROKER, LLM_TOPIC

import os

OS_HOST = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
os_client = OpenSearch(OS_HOST)

def indexer_loop():
    """Consume from llm-results and intelligent-segments and update OpenSearch."""
    consumer = KafkaConsumer(
        "llm-results", "intelligent-segments",
        bootstrap_servers=os.getenv("KAFKA_BROKER", "kafka:9092"),
        value_deserializer=lambda x: json.loads(x.decode("utf-8")),
        enable_auto_commit=True,
        auto_offset_reset="latest",
        group_id="intelligence-indexer-v5"
    )
    
    for msg in consumer:
        try:
            event = msg.value
            call_id = event.get("call_id")
            embedding = event.get("embedding", [])
            print(f"DEBUG: Processing event for {call_id}, embedding length: {len(embedding)}")
            if not call_id:
                continue
                
            # Use Painless script to update the chunk in the segments/chunks array
            script = {
                "source": """
                    if (ctx._source.chunks != null) {
                        for (int i = 0; i < ctx._source.chunks.length; i++) {
                            if (ctx._source.chunks[i].text == params.chunk.text || (ctx._source.chunks[i].start_time == params.chunk.start_time && ctx._source.chunks[i].end_time == params.chunk.end_time)) {
                                ctx._source.chunks[i].label = params.chunk.label;
                                ctx._source.chunks[i].cluster_id = params.chunk.cluster;
                                ctx._source.chunks[i].sentiment = params.chunk.sentiment;
                                if (params.chunk.embedding != null && params.chunk.embedding.size() > 0) {
                                    ctx._source.chunks[i].embedding = params.chunk.embedding;
                                }
                                return;
                            }
                        }
                        ctx._source.chunks.add(params.chunk);
                    } else {
                        ctx._source.chunks = [params.chunk];
                    }
                """,
                "lang": "painless",
                "params": {
                    "chunk": {
                        "text": event.get("segment") or event.get("text", ""),
                        "start_time": event.get("start", 0),
                        "end_time": event.get("end", 0),
                        "label": event.get("label", ""),
                        "cluster": event.get("cluster_id", -1),
                        "sentiment": event.get("sentiment", "Neutral"),
                        "embedding": event.get("embedding", [])
                    }
                }
            }
            
            os_client.update(
                index="speech_transcripts_nested",
                id=str(call_id),
                body={"script": script},
                retry_on_conflict=3
            )
            print(f"Indexed/Updated chunk for call {call_id} to OpenSearch", flush=True)
        except Exception as e:
            print(f"Indexer Error: {e}")
            with open("error_log.txt", "a") as f:
                f.write(f"Indexer Error: {e}\n")

def main():
    threading.Thread(target=indexer_loop, daemon=True).start()
    
    print("Starting Intelligence Service Router...")
    consumer = create_consumer()
    for msg in consumer:
        result = decide(msg.value)
        if result.get("label") == "pending_llm":
            send(LLM_TOPIC, result)
        else:
            send(OUTPUT_TOPIC, result)
        print("Processed", result.get("call_id"))

if __name__ == "__main__":
    main()
