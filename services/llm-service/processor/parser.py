"""LLM response parser for the llm-service."""


def parse_response(response, batch):
    """Parse the LLM response safely, padding missing labels with 'unknown'."""
    out = []
    
    label_map = {}
    if isinstance(response, list):
        for item in response:
            if isinstance(item, dict) and "id" in item:
                label_map[item["id"]] = item.get("label", "unknown")
                
    for i, b in enumerate(batch):
        label = label_map.get(i, "unknown")
        out.append({"text": b.get("text", ""), "label": label})
        
    return out
