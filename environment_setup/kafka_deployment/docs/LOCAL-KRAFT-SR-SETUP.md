# Local KRaft Kafka + Schema Registry Setup (WSL / Podman)

## Prerequisites (WSL)
```bash
# Podman + Podman Compose
sudo apt-get install -y podman podman-compose
# or via pip if podman-compose is not in apt
pip install podman-compose

# Python 3.8+ (for schema validation scripts)
python3 --version

# curl (for schema registration / health checks)
curl --version
```

## One-command full setup from WSL (recommended)
```bash
# Run from WSL terminal — copies project to WSL native FS then does everything
bash /mnt/c/Verint/Project2/Opensearch-vip26/environment_setup/kafka_deployment/scripts/wsl-deploy.sh
```

## One-command full setup (already inside kafka_deployment/)
```bash
# from the kafka_deployment/ directory inside WSL
cp .env.example .env          # copy env config once
make local                    # validate → start → wait → topics → schemas → smoke
```

## Step-by-step (if you need to run stages individually)
```bash
cp .env.example .env

make validate        # check all .avsc schemas are well-formed
make compatibility   # verify v1→v2 backward compatibility

make up              # start Confluent Kafka + Schema Registry containers
make wait            # block until both services are healthy (~30–60 s)
make topics          # create 6 primary topics + 4 DLQ topics
make schemas         # register all V1 Avro schemas with Schema Registry
make smoke           # produce one V1 CallTranscriptEvent to call-transcripts
```

## Tear down
```bash
make down            # stop containers and remove volumes
```

## Verify manually
```bash
# List all registered schema subjects
curl http://localhost:8081/subjects

# Inspect a specific subject
curl http://localhost:8081/subjects/call-transcripts-value/versions/latest

# List Kafka topics (inside the container)
podman exec kafka kafka-topics --bootstrap-server kafka:29092 --list

# Describe a single topic
podman exec kafka kafka-topics --bootstrap-server kafka:29092 \
  --describe --topic call-transcripts
```

## Ports exposed to WSL host
| Service         | Host port |
|-----------------|-----------|
| Kafka broker    | 9092      |
| Kafka JMX       | 9101      |
| Schema Registry | 8081      |

## Topics created
| Topic                  | Partitions | Purpose                    |
|------------------------|------------|----------------------------|
| call-transcripts       | 6          | Raw ingestion → segmentation |
| call-segments          | 6          | Segmented turns → ML        |
| ml-enriched-segments   | 6          | ML-enriched → intelligence  |
| intelligent-segments   | 6          | Labelled output             |
| llm-tasks              | 6          | LLM escalation requests     |
| llm-results            | 6          | LLM label results           |
| segmentation-dlq       | 3          | Dead-letter: segmentation   |
| realtime-ml-dlq        | 3          | Dead-letter: realtime-ml    |
| intelligence-dlq       | 3          | Dead-letter: intelligence   |
| llm-dlq                | 3          | Dead-letter: llm            |
