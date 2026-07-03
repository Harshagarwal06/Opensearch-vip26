"""Batch LLM processing pipeline for the llm-service."""
from prompts.label_prompt import build_prompt
from llm.client import call_llm
from processor.parser import parse_response


def process_batch(batch):
    """Run *batch* through the LLM and return enriched results."""
    texts = [b.get("text") or b.get("segment", "") for b in batch]
    prompt = build_prompt(texts)
    response = call_llm(prompt)
    parsed = parse_response(response, batch)
    out = []
    for item, src in zip(parsed, batch):
        d = dict(src)
        d["label"] = item.get("label", "unknown")
        out.append(d)
    return out
