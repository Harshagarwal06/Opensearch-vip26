Here is the **Segmentation Service — Execution Steps Sequence**:

---

## Segmentation Service — Execution Flow

### Entry Points
There are **two parallel pipelines**:

| File | Purpose |
|---|---|
| consumer.py | **Main enrichment pipeline** — consumes, enriches, indexes |
| app.py | **Simple segmentation pipeline** — segments and re-publishes to Kafka |

---

### Pipeline A — consumer.py (Full ML Pipeline)

```
1. consume()
   └── KafkaConsumer listens on topic: "call-transcripts"

2. For each Kafka message:
   a. Parse payload → extract metadata (ContactID, AgentName, CustomerID)
   b. get_centroids(tenant) → fetch cluster centroids from Redis (Dragonfly)

3. extract_segments(tx)
   └── Detect payload format (plainTextTime / transcript_detailed / raw_file / list)
   └── Fuse consecutive same-speaker words → speaker turns
   └── Output: [{speaker, text, start, end}, ...]

4. _assign_gaps(segments)
   └── Compute silence gap_before each segment

5. _process_segments(segments, centroids)
   a. For each segment:
      - embed(text)         → POST → realtime-ml-service:8005/embed → vector
      - assign_cluster()    → cosine similarity vs Redis centroids → cluster_id
      - Track agent_talk / cust_talk durations
   └── Output: final_segments, final_chunks, agent_talk, cust_talk

6. enrich_call_transcript(full_text)  [enrichment.py]
   a. analyze_sentiment()   → keyword rules + DistilBERT (HuggingFace)
   b. get_intent()          → keyword rules → technical_issue / escalation / etc.
   c. get_topic()           → keyword matching → billing / technical_support / etc.
   d. get_frustration()     → keyword scoring → Low / Medium / High
   e. extract_entities()    → regex → phone, email, account numbers
   f. compute_qa_score()    → rule-based (greeting, empathy, resolution)
   └── Output: {sentiment, intent, topic, frustration, entities, qa_score}

7. _DocBuilder.build()
   └── Assembles full OpenSearch document:
       call_id, call_date, agent_id, customer_id,
       overall_sentiment, primary_intent, primary_topic,
       frustration_level, qa_score, entities,
       talk_times, silence_time, duration_seconds,
       segments[], chunks[]  (with embeddings + cluster IDs)

8. _index_doc(doc, call_id)
   └── Indexes into OpenSearch:
       - "speech_transcripts_nested"
       - "speech_transcripts_flat"
```

---

### Pipeline B — app.py (Simple Segment + Re-publish)

```
1. KafkaConsumer listens on "call-transcripts"

2. For each message:
   a. extract_segments(tx)   → fuse speaker turns
   b. Publish each segment   → KafkaProducer → "call-segments"
```

---

### Pipeline C — `pipeline/hybrid_segment_pipeline.py` (Hybrid / LLM-refined)

```
1. process_transcript(transcript)
   a. filter_customer_segments() → keep only customer utterances
   b. create_windows()           → sliding text windows

2. embed_batch(window_texts)      → batch embed all windows

3. _build_coarse_segments()
   a. cosine similarity between consecutive windows
   b. If sim < SIM_THRESHOLD      → new segment boundary
   c. intent_changed()            → classifier check for topic shift
   d. compute_confidence()        → merge or flag as low-confidence

4. _apply_llm_refinement()
   └── Low-confidence segments → POST → LLM refine service
   └── Merge refined text back into final segments

5. Return: [{call_id, segment, start, end, refined_by_llm}, ...]
```

---

### Data Flow Summary

```
Kafka [call-transcripts]
       │
       ├─► consumer.py ──► extract_segments ──► embed + cluster ──► enrich ──► OpenSearch
       │
       ├─► app.py ────────► extract_segments ──────────────────────────────► Kafka [call-segments]
       │
       └─► hybrid_pipeline ► windows ──► embed_batch ──► coarse segs ──► LLM refine ──► segments[]
