FROM python:3.11-slim
WORKDIR /app
COPY services/feature-store/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/feature-store .
# Schema is managed by dragonfly_schema_step — not owned by this service.
# Build context must be the project root: podman build -f services/feature-store/Dockerfile .
COPY environment_setup/dragonfly_deployment/schema/feature-store_dragonfly_schema.py /app/dragonfly_schema.py
CMD ["python", "app.py"]
