# Full Project Structure

```text
kafka_avro_enterprise_netflix_harness/
├── .github/workflows/schema-ci.yml
├── .harness/
│   ├── pipeline.yaml
│   ├── service.yaml
│   └── environment.yaml
├── common/error-envelope/v1/schema.avsc
├── common/error-envelope/v2/schema.avsc
├── events/*/{v1,v2}/schema.avsc
├── http/*/{v1,v2}/schema.avsc
├── infra/
│   ├── docker-compose.yml
│   ├── podman/compose.yaml
│   └── terraform/
│       ├── versions.tf
│       ├── variables.tf
│       ├── main.tf
│       ├── outputs.tf
│       └── modules/k8s_app/README.md
├── deploy/
│   ├── contracts/subject-ownership.yaml
│   └── helm/kafka-avro-platform/
│       ├── Chart.yaml
│       ├── values.yaml
│       └── templates/
│           ├── _helpers.tpl
│           ├── configmap.yaml
│           ├── deployment.yaml
│           └── service.yaml
├── scripts/
│   ├── validate_schemas.py
│   ├── check_compatibility.py
│   ├── local/*.sh
│   └── release/*.sh
├── docs/
│   ├── FULL-STRUCTURE.md
│   ├── LOCAL-KRAFT-SR-SETUP.md
│   ├── NETFLIX-STYLE-EVENT-CONTRACT-PATTERN.md
│   ├── HARNESS-RELEASE-FLOW.md
│   └── TEST-STEPS.md
├── tests/samples/
│   ├── call-transcript.sample.json
│   └── local-script-results.json
├── GIT-SPEC.md
├── repo-spec.yaml
├── ONE-SHOT-PROMPT.md
├── .env.example
├── .gitignore
├── Makefile
└── README.md
```
