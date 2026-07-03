# Journey Builder Service with Shared Observability

This is the final clean Python codebase without Java-style namespace folders.

## Package layout

```text
src/
  observability/
    ... shared W3C Trace Context + async tracing utilities
  journey_builder/
    ... multipipeline journey builder service using observability
```

## What this project implements

- Clean shared `observability` package
- W3C Trace Context-compatible propagation using `traceparent`
- `tracestate`, `x-correlation-id`, and legacy `x-trace-id` support
- async-safe context propagation using `ContextVar`
- async tracing spans for internal operations
- FastAPI middleware
- Kafka header propagation
- outgoing HTTP propagation
- structured JSON logs with trace/span/correlation fields
- multipipeline Journey Builder using:
  - rule classifier
  - ML/enrichment classifier
  - embedding similarity classifier
  - FSM transition engine
  - confidence engine
  - LLM gate and budget controller
  - risk engine
  - causal insight engine
  - next-best-action engine
  - Feature Store adapter
  - OpenSearch adapter
  - Kafka publish/consume support

## Run locally

```bash
pip install -r requirements.txt
uvicorn journey_builder.app:app --host 0.0.0.0 --port 8080
```

## Run validation

```bash
python scripts/compile_check.py
python contracts/kafka/validate_avro.py
python contracts/feature_store/validate_feature_schema.py
```

## Example request

```bash
curl -X POST http://localhost:8080/journey \
  -H 'Content-Type: application/json' \
  -H 'traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01' \
  -H 'x-correlation-id: customer-journey-123' \
  -d @examples/sample_request.json
```
