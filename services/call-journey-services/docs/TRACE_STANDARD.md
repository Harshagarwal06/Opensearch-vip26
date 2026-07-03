# Distributed Trace Standard

## Required inbound HTTP headers

```text
traceparent
tracestate
x-correlation-id
x-trace-id
```

## Required outbound HTTP headers

```text
traceparent
tracestate
x-correlation-id
x-trace-id
```

## Required Kafka headers

```text
traceparent
tracestate
x-correlation-id
x-trace-id
tenant-id
call-id
service-name
```

## Required log fields

```text
service_name
trace_id
span_id
parent_span_id
correlation_id
```

## Design rule

Do not create a central Trace ID API.

Every service extracts existing context or generates locally when absent.
