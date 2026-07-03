# Terraform + Helm + Harness Release Flow

## Flow summary
1. **CI gate** validates all Avro contracts and checks backward compatibility.
2. **Artifact preparation** lints and packages the Helm chart.
3. **Terraform apply** ensures namespace and Helm release resources are ready.
4. **Harness deployment stage** rolls out the chart to the target environment.
5. **Post-deploy verification** can be added later to validate Schema Registry subjects, topic connectivity and metrics.

## Files involved
- `.harness/pipeline.yaml`
- `.harness/service.yaml`
- `.harness/environment.yaml`
- `infra/terraform/*.tf`
- `deploy/helm/kafka-avro-platform/*`
- `scripts/release/render-helm.sh`
- `scripts/release/terraform-plan.sh`
