# Call Intelligence Platform — Full Complete Package

This package contains a **complete regenerated codebase** for the streaming call intelligence platform.

## Services included
1. feature-store
2. ingestion-service
3. segmentation-service
4. realtime-ml-service
5. intelligence-service
6. llm-service
7. analytics-monitoring-service
8. api-gateway

## Flow
Single or batch call -> ingestion-service -> Kafka(call-transcripts)
-> segmentation-service -> Kafka(call-segments)
-> realtime-ml-service -> Kafka(ml-enriched-segments)
-> intelligence-service -> intelligent-segments / llm-tasks
-> llm-service -> llm-results
-> analytics-monitoring-service / api-gateway
