from dataclasses import dataclass


@dataclass
class DecisionContext:
    stage: str
    final_confidence: float
    has_conflicting_signals: bool
    risk_score: float
    is_high_value_customer: bool
    repeated_unknown_stage_count: int = 0


class LLMGate:
    def __init__(self, confidence_threshold: float = 0.72):
        self.confidence_threshold = confidence_threshold

    def should_use_llm(self, ctx: DecisionContext) -> bool:
        if ctx.final_confidence >= self.confidence_threshold:
            return False
        if ctx.stage == "unknown":
            return True
        if ctx.has_conflicting_signals:
            return True
        if ctx.is_high_value_customer and ctx.risk_score > 0.80:
            return True
        if ctx.repeated_unknown_stage_count >= 2:
            return True
        return False
