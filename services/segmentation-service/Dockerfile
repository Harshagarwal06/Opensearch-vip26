FROM python:3.10 

WORKDIR /app 

COPY services/segmentation-service/requirements.txt . 
RUN pip install --upgrade pip setuptools wheel
RUN pip install --no-cache-dir -r requirements.txt 

# Copy the entire service directory
COPY services/segmentation-service/ .

# Schema is managed by dragonfly_schema_step — not owned by this service.
# Build context must be the project root: podman build -f services/segmentation-service/Dockerfile .
COPY environment_setup/dragonfly_deployment/schema/segmentation-service_dragonfly_schema.py /app/dragonfly_schema.py

CMD ["python", "consumer.py"]
