from journey_builder.models import EnrichedSegment


class LLMFallbackClassifier:
    def __init__(self, llm_client=None):
        self.llm_client = llm_client

    async def predict(self, segment: EnrichedSegment, previous_stage: str) -> dict:
        if self.llm_client:
            return await self.llm_client.classify_stage(segment, previous_stage)
        if segment.sentiment_score < -0.5:
            return {"stage": "customer_concern", "confidence": 0.88, "reason": "Fallback inferred concern from negative sentiment."}
        return {"stage": "investigation", "confidence": 0.75, "reason": "Fallback defaulted to investigation."}
