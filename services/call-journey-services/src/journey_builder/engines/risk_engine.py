class RiskEngine:
    def evaluate(self, sentiment_score: float, stage: str) -> dict:
        if stage == "customer_concern" and sentiment_score < -0.65:
            return {"level": "HIGH", "score": 0.85, "reason": "Customer concern with negative sentiment."}
        if sentiment_score < -0.40:
            return {"level": "MEDIUM", "score": 0.55, "reason": "Negative sentiment detected."}
        return {"level": "LOW", "score": 0.10, "reason": "No major risk signal."}
