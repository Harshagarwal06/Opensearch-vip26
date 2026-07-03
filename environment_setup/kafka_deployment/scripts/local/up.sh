#!/usr/bin/env bash
set -euo pipefail
ENGINE="${1:-podman}"
if [[ "$ENGINE" == "podman" ]]; then
  podman compose -f infra/podman/compose.yaml up -d
elif [[ "$ENGINE" == "docker" ]]; then
  docker compose -f infra/docker/compose.yaml up -d
else
  echo "Usage: $0 [podman|docker]" >&2; exit 1
fi
