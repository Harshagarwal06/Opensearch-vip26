FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8080 8011 8012 8013 8014 8015 8016 8017
CMD ["uvicorn", "mock_services.main:app", "--host", "0.0.0.0", "--port", "8080"]
