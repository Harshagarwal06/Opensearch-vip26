# Test Steps

## Contract validation
```bash
make validate
make compatibility
```

## Local platform startup
```bash
cp .env.example .env
make up-docker
make wait-local-docker
make create-topics-docker
make register-schemas
make smoke-docker
```

## Terraform + Helm sanity checks
```bash
bash scripts/release/terraform-plan.sh
bash scripts/release/render-helm.sh > /tmp/platform.yaml
```

## Negative compatibility test
1. Remove or rename a required `v1` field from any `v2/schema.avsc`.
2. Run `make compatibility`.
3. Expect a failure.
