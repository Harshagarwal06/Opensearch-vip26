# Enterprise Multi-Service Test Suite

This repository provides a complete service-level and end-to-end test suite for the following services:

- `api-gateway`
- `feature-store`
- `intelligence-service`
- `llm-service`
- `analytics-monitoring-service`
- `ingestion-service`
- `realtime-ml-service`
- `segmentation-service`

It follows the same enterprise testing standard as the full segmentation enterprise codebase:

- API contract tests
- Health/readiness tests
- Auth and gateway tests
- Feature validation tests
- ML inference tests
- LLM endpoint tests
- Async job lifecycle tests
- Kafka event-flow validation tests
- DragonFlyDB / Redis-compatible job tracking tests
- OpenTelemetry trace propagation checks
- Cross-service end-to-end journey tests
- Load tests
- Postman collection
- Local mock services for independent validation
- Docker Compose for local test execution
- Kubernetes-friendly environment configuration

---

## 1. Full Project Structure

```text
enterprise-multi-service-test-suite/
├── README.md
├── requirements.txt
├── pytest.ini
├── .env.example
├── docker-compose.yml
├── MANIFEST.txt
├── config/
│   └── services.yaml
├── common/
│   ├── __init__.py
│   ├── config.py
│   ├── http_client.py
│   ├── assertions.py
│   ├── polling.py
│   ├── tracing.py
│   ├── schemas.py
│   └── data_factory.py
├── mock_services/
│   ├── __init__.py
│   └── main.py
├── tests/
│   ├── conftest.py
│   ├── test_00_service_health.py
│   ├── test_api_gateway.py
│   ├── test_feature_store.py
│   ├── test_intelligence_service.py
│   ├── test_llm_service.py
│   ├── test_analytics_monitoring_service.py
│   ├── test_ingestion_service.py
│   ├── test_realtime_ml_service.py
│   ├── test_segmentation_service.py
│   ├── test_cross_service_e2e.py
│   ├── test_testcontainers_kafka_dragonfly.py
│   └── load/
│       └── locustfile.py
├── postman/
│   ├── enterprise_services.postman_collection.json
│   └── enterprise_local.postman_environment.json
└── scripts/
    ├── run_local_mock.sh
    ├── run_tests.sh
    └── validate_compile.py
```

---

## 2. Test Flow Explanation

### 2.1 Service-Level Flow

Each service is tested independently using this pattern:

```text
Health check
  ↓
Readiness check
  ↓
Contract validation
  ↓
Functional positive test
  ↓
Negative validation test
  ↓
Trace propagation check
```

### 2.2 Cross-Service E2E Flow

```text
Client
  ↓
api-gateway
  ↓
ingestion-service
  ↓
feature-store
  ↓
segmentation-service async job
  ↓
Dragonflag lifecycle: INGESTED → QUEUED → PROCESSING → COMPLETED
  ↓
realtime-ml-service prediction
  ↓
intelligence-service decision
  ↓
llm-service summarization
  ↓
analytics-monitoring-service event/metric validation
```

### 2.3 Trace Propagation Standard

Every test sends a W3C `traceparent` header:

```text
traceparent: 00-12345678901234567890123456789012-1234567890123456-01
```

Services should preserve or record the trace context for distributed tracing.

---

## 3. Local WSL Ubuntu Setup

### 3.1 Install prerequisites

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip docker.io docker-compose-plugin curl
sudo usermod -aG docker $USER
```

Close and reopen WSL, then verify:

```bash
docker version
docker compose version
```

### 3.2 Create virtual environment

```bash
cd enterprise-multi-service-test-suite
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3.3 Run local mock services

The test suite includes local mock services so the tests can be validated even before real services are connected.

```bash
docker compose up --build
```

Mock service endpoints:

```text
api-gateway:                    http://localhost:8080
feature-store:                  http://localhost:8011
intelligence-service:           http://localhost:8012
llm-service:                    http://localhost:8013
analytics-monitoring-service:   http://localhost:8014
ingestion-service:              http://localhost:8015
realtime-ml-service:            http://localhost:8016
segmentation-service:           http://localhost:8017
```

### 3.4 Run tests against local mocks

```bash
source .venv/bin/activate
pytest -v
```

### 3.5 Run tests against real services

Update environment variables or `.env` based on `.env.example`:

```bash
export API_GATEWAY_URL="https://your-api-gateway"
export FEATURE_STORE_URL="https://your-feature-store"
export INTELLIGENCE_SERVICE_URL="https://your-intelligence-service"
export LLM_SERVICE_URL="https://your-llm-service"
export ANALYTICS_MONITORING_SERVICE_URL="https://your-analytics-monitoring-service"
export INGESTION_SERVICE_URL="https://your-ingestion-service"
export REALTIME_ML_SERVICE_URL="https://your-realtime-ml-service"
export SEGMENTATION_SERVICE_URL="https://your-segmentation-service"
pytest -v
```

---

## 4. Kubernetes Testing Setup

Port-forward each service from your Kubernetes namespace, or point env vars directly to your ingress URLs.

Example port-forward pattern:

```bash
kubectl -n enterprise port-forward svc/api-gateway 8080:80
kubectl -n enterprise port-forward svc/feature-store 8011:80
kubectl -n enterprise port-forward svc/intelligence-service 8012:80
kubectl -n enterprise port-forward svc/llm-service 8013:80
kubectl -n enterprise port-forward svc/analytics-monitoring-service 8014:80
kubectl -n enterprise port-forward svc/ingestion-service 8015:80
kubectl -n enterprise port-forward svc/realtime-ml-service 8016:80
kubectl -n enterprise port-forward svc/segmentation-service 8017:80
```

Then run:

```bash
pytest -v
```

---

## 5. Testcontainers Kafka + DragonFlyDB Tests

These tests validate real infrastructure behavior using Docker containers.

```bash
pytest tests/test_testcontainers_kafka_dragonfly.py -v
```

The DragonFlyDB validation uses Redis-compatible behavior. If your CI supports custom images, replace the Redis-compatible container with `ghcr.io/dragonflydb/dragonfly` in the test.

---

## 6. Postman Execution

Import:

- `postman/enterprise_services.postman_collection.json`
- `postman/enterprise_local.postman_environment.json`

Run the collection after starting local mocks or real services.

---

## 7. Load Testing

```bash
locust -f tests/load/locustfile.py --host http://localhost:8080
```

Open:

```text
http://localhost:8089
```

---

## 8. Validation Performed During Package Generation

The generated package was validated for:

- Python syntax compilation
- Required file presence
- Complete test modules for all requested services
- Mock service implementation completeness
- Postman collection presence
- Local execution scripts presence
