#!/bin/bash
cd "/mnt/c/Users/Varshil.Porecha/OneDrive - Verint Systems Ltd/Desktop/Ingestion_service_Opensearch"
podman login -u='varshil_porecha+robot_ingestion' -p='L37FMU8CW6P03EQJCC2QVBQSN0INUPWWQMM6R4YXP680726YLUCOD44Y89VYPD68' quay.hydra.verint.com
podman build -t quay.hydra.verint.com/varshil_porecha/opensearch_ingestion-vip26:latest .
podman push quay.hydra.verint.com/varshil_porecha/opensearch_ingestion-vip26:latest
