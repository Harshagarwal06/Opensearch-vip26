"""Segmentation service: reads call transcripts from Kafka and publishes segments."""
# pylint: disable=duplicate-code
import json

from kafka import KafkaConsumer, KafkaProducer

# ---- CONFIG ----
KAFKA = "kafka:9092"
INPUT_TOPIC = "call-transcripts"
OUTPUT_TOPIC = "call-segments"

# ---- SETUP ----
consumer = KafkaConsumer(
    INPUT_TOPIC,
    bootstrap_servers=KAFKA,
    value_deserializer=lambda x: json.loads(x.decode("utf-8")),
    enable_auto_commit=True,
    group_id="segmentation-group"
)

producer = KafkaProducer(
    bootstrap_servers=KAFKA,
    value_serializer=lambda v: json.dumps(v).encode("utf-8")
)


def _parse_items(tx):
    """Parse a transcript payload into a flat list of verbatim items."""
    if tx.get("plainTextTime", {}).get("verbatims"):
        return tx["plainTextTime"]["verbatims"]
    if tx.get("transcript_detailed", {}).get("words"):
        return tx["transcript_detailed"]["words"]
    if isinstance(tx, dict) and tx.get("type") == "raw_file":
        items = []
        for line in tx.get("content", "").split("\n"):
            if ":" in line:
                sp, txt = line.split(":", 1)
                items.append({"sp": sp.strip(), "w": txt.strip()})
        return items
    if isinstance(tx, dict) and tx.get("segments"):
        return tx["segments"]
    if isinstance(tx, list):
        return tx
    return []


def extract_segments(tx):
    """Extract speaker-fused segments from a transcript payload."""
    items = _parse_items(tx)
    segments = []
    current_speaker = None
    current_text = []
    start_time = 0

    for item in items:
        if not isinstance(item, dict):
            continue
        speaker = str(
            item.get("sp") or item.get("speaker")
            or item.get("role") or "unknown"
        )
        text = str(
            item.get("w") or item.get("text")
            or item.get("transcript") or item.get("message") or ""
        ).strip()
        if not text:
            continue

        s_time = item.get("s") or item.get("start_time") or 0

        if speaker != current_speaker and current_text:
            segments.append({
                "speaker": current_speaker,
                "text": " ".join(current_text),
                "time": start_time
            })
            current_text = []
            current_speaker = speaker
            start_time = s_time
        elif not current_text:
            current_speaker = speaker
            start_time = s_time

        current_text.append(text)

    if current_text:
        segments.append({
            "speaker": current_speaker,
            "text": " ".join(current_text),
            "time": start_time
        })

    return segments


def main():
    """Start the segmentation service consumer loop."""
    print("Starting Segmentation Service...")
    for msg in consumer:
        try:
            tx = msg.value
            call_id = (
                tx.get("metadata", {}).get("ContactID")
                or tx.get("call_id")
                or tx.get("mediaId")
                or "unknown_call_id"
            )
            segments = extract_segments(tx)
            
            for idx, seg in enumerate(segments):
                event = {
                    "call_id": call_id,
                    "segment": seg["text"],
                    "start": seg["time"],
                    "end": seg["time"] + len(seg["text"].split()) * 0.3, # approximate end
                    "window_ids": [idx],
                    "needs_refinement": False
                }
                producer.send(OUTPUT_TOPIC, value=event)
                
            print(f"Extracted {len(segments)} segments for call {call_id} and published to {OUTPUT_TOPIC}")
        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"Error processing segmentation: {e}")


if __name__ == "__main__":
    main()
