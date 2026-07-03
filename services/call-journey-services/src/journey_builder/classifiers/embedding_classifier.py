from journey_builder.models import EnrichedSegment


class EmbeddingSimilarityClassifier:
    def __init__(self, opensearch_client):
        self.opensearch = opensearch_client

    async def predict(self, segment: EnrichedSegment) -> tuple[str, float]:
        if not segment.embedding:
            return "unknown", 0.0
        matches = await self.opensearch.search_stage_patterns(segment.tenant_id, segment.embedding, top_k=3)
        if not matches:
            return "unknown", 0.0
        best = matches[0]
        if best.get("score", 0.0) >= 0.86:
            return best.get("stage", "unknown"), float(best.get("score", 0.0))
        return "unknown", float(best.get("score", 0.0))
