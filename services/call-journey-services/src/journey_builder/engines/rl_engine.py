class RLNextBestActionEngine:
    def recommend(self, stage: str, sentiment_score: float, risk_level: str) -> dict:
        if risk_level == "HIGH":
            return {"action": "escalate_and_reassure", "confidence": 0.82, "reason": "High risk concern requires escalation plus reassurance."}
        if stage == "customer_concern":
            return {"action": "acknowledge_concern_and_explain_next_steps", "confidence": 0.78, "reason": "Customer concern should be acknowledged."}
        if stage == "investigation":
            return {"action": "ask_targeted_diagnostic_question", "confidence": 0.70, "reason": "More information is needed."}
        return {"action": "continue_normal_flow", "confidence": 0.65, "reason": "No intervention needed."}
