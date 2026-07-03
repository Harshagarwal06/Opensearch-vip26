FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


# Copy the entire ingest_app folder to /app/ingest_app
COPY . ./ingest_app/

# Expose port
EXPOSE 8001

CMD ["uvicorn", "ingest_app.main:app", "--host", "0.0.0.0", "--port", "8001"]
