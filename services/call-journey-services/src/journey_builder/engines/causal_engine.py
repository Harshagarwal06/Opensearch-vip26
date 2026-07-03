class CausalEngine:
    def analyze(self, text: str, stage: str, sentiment_score: float) -> dict:
        t = text.lower()
        if "continue to happen" in t or "make sure" in t:
            return {"root_cause": "repeat_issue_fear", "impact": 0.62, "reason": "Customer explicitly fears recurrence."}
        if "recording" in t:
            return {"root_cause": "recording_issue", "impact": 0.50, "reason": "Recording-related issue detected."}
        if stage == "customer_concern":
            return {"root_cause": "customer_concern", "impact": 0.45, "reason": "Concern stage detected."}
        return {"root_cause": "unknown", "impact": 0.10, "reason": "No dominant cause detected."}
