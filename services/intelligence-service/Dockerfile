FROM python:3.11-slim
WORKDIR /app
COPY services/intelligence-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/intelligence-service .
# Schema is managed by dragonfly_schema_step — not owned by this service.
# Build context must be the project root: podman build -f services/intelligence-service/Dockerfile .
COPY environment_setup/dragonfly_deployment/schema/intelligence-service_dragonfly_schema.py /app/dragonfly_schema.py
CMD ["python", "app.py"]
