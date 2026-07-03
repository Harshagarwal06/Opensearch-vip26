# Call Intelligence Platform — AsyncAPI + OpenAPI Specs

This package contains contract-first API specifications for the platform:

- `asyncapi/platform-asyncapi.yaml` — Kafka / event-driven contracts
- `openapi/ingestion-service.openapi.yaml`
- `openapi/feature-store.openapi.yaml`
- `openapi/llm-service.openapi.yaml`
- `openapi/analytics-monitoring-service.openapi.yaml`
- `openapi/api-gateway.openapi.yaml`
- `SPEC_INDEX.md` — quick navigation + usage guidance

## Recommended usage
- Use **AsyncAPI** for event contracts and topic documentation.
- Use **OpenAPI** for HTTP services.
- Keep these specs version-aligned with the platform schemas and services.
