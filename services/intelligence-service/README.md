# Intelligence Service (Production-Grade)

## Overview
Cost-optimized decision engine for routing segments.

## Decision Flow
1. Cluster shortcut
2. Cache lookup (feature store)
3. Similarity reuse
4. Intent classifier
5. Async LLM fallback

## Run
pip install -r requirements.txt
python app.py
