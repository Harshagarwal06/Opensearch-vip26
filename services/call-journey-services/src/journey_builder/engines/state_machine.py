class JourneyStateMachine:
    VALID = {
        "start": {"greeting", "validation", "investigation"},
        "greeting": {"validation", "investigation", "customer_concern", "closure"},
        "validation": {"investigation", "customer_concern", "resolution"},
        "investigation": {"customer_concern", "resolution", "escalation", "closure"},
        "customer_concern": {"resolution", "escalation", "investigation"},
        "resolution": {"closure", "investigation"},
        "escalation": {"resolution", "closure"},
        "closure": {"closure"},
        "unknown": {"investigation", "customer_concern", "resolution", "closure"},
    }

    def transition(self, previous_stage: str, candidate_stage: str) -> tuple[str, float]:
        previous = previous_stage or "start"
        allowed = self.VALID.get(previous, {"investigation"})
        if candidate_stage in allowed:
            return candidate_stage, 0.95
        if candidate_stage == "unknown":
            return "investigation", 0.50
        return "investigation", 0.45
