class LLMBudgetController:
    def __init__(self, max_rate: float = 0.05):
        self.max_rate = max_rate
        self.total = 0
        self.llm_used = 0

    def allow(self, tenant_id: str) -> bool:
        self.total += 1
        current_rate = self.llm_used / max(self.total, 1)
        if current_rate < self.max_rate:
            self.llm_used += 1
            return True
        return False

    def current_rate(self) -> float:
        return round(self.llm_used / max(self.total, 1), 4)
