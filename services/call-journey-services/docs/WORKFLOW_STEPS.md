# Detailed Workflow Steps

## Step 1 — Receive request or Kafka event

Input may arrive through:

- `POST /journey`
- Kafka topic `ml-enriched-segments`

## Step 2 — Extract distributed trace context

The service extracts these headers:

```text
traceparent
tracestate
x-correlation-id
x-trace-id
```

For Kafka, it extracts equivalent Kafka headers.

## Step 3 — Create local service span

If a valid `traceparent` exists, the same `trace_id` is reused and a new `span_id` is created.

If not, a new `trace_id` and `span_id` are generated.

## Step 4 — Validate segment data

Pydantic models validate enriched segment fields such as:

- tenant_id
- call_id
- segment_id
- text
- sentiment_score
- intent
- embedding

## Step 5 — Run rule classifier

Obvious text patterns are classified cheaply.

Example:

```text
continue to happen -> customer_concern
thank you / bye -> closure
```

## Step 6 — Run ML/enrichment classifier

Uses upstream enrichment values:

- intent
- intent_confidence
- sentiment_score
- cluster_score

## Step 7 — Run embedding similarity classifier

If embedding exists, the service can query OpenSearch stage-pattern index.

The current code is adapter-based and safe by default.

## Step 8 — Resolve candidate stage

The highest-confidence non-unknown classifier result is selected.

## Step 9 — Apply FSM transition

The FSM prevents invalid stage jumps.

Example valid path:

```text
investigation -> customer_concern -> resolution -> closure
```

## Step 10 — Compute final confidence

Weighted score:

```text
0.30 rule + 0.30 ML + 0.25 embedding + 0.15 FSM
```

## Step 11 — Decide LLM fallback

LLM is used only if:

- confidence is low
- signals conflict
- stage is unknown
- repeated unknown stages occur
- high-value customer has high risk

## Step 12 — Enforce LLM budget

Default max rate is 5%.

## Step 13 — Enrich decision

The service adds:

- risk
- causal insight
- next best action

## Step 14 — Persist and publish

The final document is sent to:

- Feature Store
- OpenSearch
- Kafka `journey-events`
- Kafka `journey-llm-audit` if LLM used
- Kafka `journey-review-needed` if review required

All outputs include trace fields.
