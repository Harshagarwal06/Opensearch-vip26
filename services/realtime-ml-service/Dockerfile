FROM python:3.10-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y gcc

# Install Python deps
COPY services/realtime-ml-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app
COPY services/realtime-ml-service .
# Schema is managed by dragonfly_schema_step — not owned by this service.
# Build context must be the project root: podman build -f services/realtime-ml-service/Dockerfile .
COPY environment_setup/dragonfly_deployment/schema/realtime-ml-service_dragonfly_schema.py /app/dragonfly_schema.py

# Expose port
EXPOSE 8005

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8005"]
