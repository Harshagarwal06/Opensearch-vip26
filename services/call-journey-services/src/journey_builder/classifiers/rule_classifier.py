from journey_builder.models import EnrichedSegment


class RuleStageClassifier:
    def predict(self, segment: EnrichedSegment) -> tuple[str, float]:
        text = segment.text.lower()
        if any(x in text for x in ["hello", "hi", "good morning", "hey"]):
            return "greeting", 0.95
        if any(x in text for x in ["thank you", "thanks", "bye", "you're welcome"]):
            return "closure", 0.93
        if any(x in text for x in ["concern", "worried", "continue to happen", "make sure this isn"]):
            return "customer_concern", 0.90
        if any(x in text for x in ["we will", "we'll", "working on it", "do our best", "start working"]):
            return "resolution", 0.86
        if any(x in text for x in ["correct right", "confirm", "that's correct", "that is correct"]):
            return "validation", 0.82
        return "unknown", 0.0
