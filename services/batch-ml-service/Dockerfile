FROM python:3.9-slim

WORKDIR /app

COPY services/batch-ml-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/batch-ml-service/batch_job.py .
COPY services/batch-ml-service/scheduler.py .
# Schema is managed by dragonfly_schema_step — not owned by this service.
# Build context must be the project root: podman build -f services/batch-ml-job/Dockerfile .
COPY environment_setup/dragonfly_deployment/schema/batch-ml-job_dragonfly_schema.py /app/dragonfly_schema.py

CMD ["python", "scheduler.py"]
