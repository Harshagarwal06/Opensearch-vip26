class ConfidenceEngine:
    def calculate(self, rule_conf: float, ml_conf: float, embedding_conf: float, fsm_conf: float) -> float:
        return round((0.30 * rule_conf) + (0.30 * ml_conf) + (0.25 * embedding_conf) + (0.15 * fsm_conf), 4)
