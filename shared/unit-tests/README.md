# Observability Unit Tests Patch

Copy these files into the root of `journey-builder-clean-observability-final`.

This patch adds unit tests for the clean `src/observability/` package.

## Apply

```bash
cp -R tests <project-root>/
cp pytest.ini <project-root>/
cp requirements-dev.txt <project-root>/
```

## Install test dependencies

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

## Run

```bash
PYTHONPATH=src pytest -q tests/observability
```

## Coverage areas

- ID generation
- W3C `traceparent` parsing
- invalid traceparent handling
- legacy `x-trace-id` fallback
- HTTP propagation
- Kafka propagation
- ContextVar async isolation
- async/sync span behavior
- logging trace-field injection
- FastAPI middleware propagation
