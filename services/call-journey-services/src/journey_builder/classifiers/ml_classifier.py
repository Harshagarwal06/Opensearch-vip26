from journey_builder.models import EnrichedSegment


class MLStageClassifier:
    def predict(self, segment: EnrichedSegment) -> tuple[str, float]:
        intent = (segment.intent or "").lower()
        sent = segment.sentiment_score
        conf = max(segment.intent_confidence, segment.cluster_score)
        if intent in ["complaint", "concern", "issue_prevention"] and sent < -0.4:
            return "customer_concern", max(0.78, conf)
        if intent in ["confirmation", "confirm", "validation"]:
            return "validation", max(0.72, conf)
        if intent in ["resolution", "action", "next_step"]:
            return "resolution", max(0.74, conf)
        if intent in ["information_request", "data_collection", "question"]:
            return "investigation", max(0.70, conf)
        if sent < -0.7:
            return "customer_concern", 0.70
        return "unknown", 0.35
