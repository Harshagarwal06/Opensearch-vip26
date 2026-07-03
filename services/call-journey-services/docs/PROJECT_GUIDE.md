# Human-Readable Project Guide

## 1. Purpose

This project provides a production-ready Journey Builder service that uses a clean shared `observability` package for distributed tracing and logging.

The previous Java-style package path was removed. The code now uses:

```text
src/observability
src/journey_builder
```

## 2. Why separate observability?

Observability is cross-cutting. Every microservice should use the same tracing, logging, HTTP propagation, and Kafka propagation behavior.

This project keeps observability independent from the Journey Builder business logic.

## 3. Runtime flow

```text
HTTP/Kafka input
  -> observability extracts traceparent
  -> Journey Builder processes segments
  -> internal async spans are created
  -> Feature Store receives trace headers
  -> OpenSearch receives trace headers
  -> Kafka output receives trace headers
  -> logs contain trace_id/span_id/correlation_id
```

## 4. Important IDs

- `trace_id`: technical distributed trace ID.
- `span_id`: current operation ID.
- `parent_span_id`: upstream operation ID.
- `correlation_id`: business correlation ID.
- `tenant_id`: tenant boundary.
- `call_id`: call domain identifier.

Do not use one ID for all responsibilities.

## 5. Observability package responsibilities

The `observability` package handles:

1. W3C `traceparent` parsing.
2. child span creation.
3. `ContextVar` async-safe storage.
4. FastAPI middleware.
5. Kafka headers.
6. outgoing HTTP headers.
7. structured logging.
8. optional OpenTelemetry setup.

## 6. Journey Builder package responsibilities

The `journey_builder` package handles:

1. enriched segment validation.
2. rule classification.
3. ML/enrichment classification.
4. embedding similarity classification.
5. FSM transition validation.
6. confidence scoring.
7. LLM fallback gating.
8. LLM budget enforcement.
9. risk/causal/RL enrichment.
10. persistence to Feature Store.
11. indexing to OpenSearch.
12. publishing to Kafka.

## 7. LLM usage strategy

LLM is last-mile fallback only.

Target:

```text
Rules + ML + embeddings + FSM = 95–99%
LLM fallback = 1–5%
```

The system uses:

- `LLMGate`
- `LLMBudgetController`
- LLM audit events
- review-needed events

## 8. How to extend

Replace adapters without changing orchestrator shape:

- Replace `EmbeddingSimilarityClassifier` OpenSearch logic with real kNN query.
- Replace `LLMFallbackClassifier` with real Azure/OpenAI/local LLM adapter.
- Replace `RLNextBestActionEngine` with trained policy model.
- Replace `CausalEngine` with DoWhy/EconML-based causal model.
