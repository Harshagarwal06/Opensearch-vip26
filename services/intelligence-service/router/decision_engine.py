from intent.classifier import classify
from cache.feature_cache import get_cached, set_cached
from cluster.labels import get_cluster_label
from similarity.similarity import find_similar, store_vector
from llm.llm_producer import send_llm


def decide(segment):
    text = segment.get("segment") or segment.get("text")
    vector = segment.get("embedding")
    cluster_id = segment.get("cluster_id")

    # 1. Cluster ML (Priority)
    label = get_cluster_label(cluster_id)
    if label:
        segment["label"] = label
        segment["path"] = "cluster_ml"
        return segment

    # 2. Rules (Regex classifier)
    intent, conf = classify(text)
    if conf > 0.6:
        segment["label"] = intent
        segment["path"] = "rule"
        if vector:
            store_vector(vector, intent)
        return segment

    # 3. Cache
    cached = get_cached(text)
    if cached:
        segment["label"] = cached
        segment["path"] = "cache"
        return segment

    # 4. Similarity ML
    if vector:
        sim = find_similar(vector)
        if sim:
            segment["label"] = sim
            segment["path"] = "similarity_ml"
            return segment

    # 5. LLM fallback
    segment["label"] = "pending_llm"
    segment["path"] = "llm"
    send_llm(segment)
    set_cached(text, "pending_llm")

    return segment
