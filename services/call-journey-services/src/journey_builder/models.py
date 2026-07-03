from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

JourneyStage = Literal["greeting", "validation", "investigation", "customer_concern", "resolution", "closure", "escalation", "unknown"]
ClassificationPath = Literal["cheap_path", "llm_fallback"]


class EnrichedSegment(BaseModel):
    tenant_id: str
    call_id: str
    segment_id: str
    text: str
    speaker: str = "Customer"
    sentiment_score: float = Field(ge=-1.0, le=1.0)
    intent: Optional[str] = None
    intent_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    embedding: Optional[List[float]] = None
    cluster_id: Optional[int] = None
    cluster_score: float = Field(default=0.0, ge=0.0, le=1.0)
    risk_score: float = Field(default=0.0, ge=0.0, le=1.0)
    is_high_value_customer: bool = False
    timestamp: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PipelineScores(BaseModel):
    rule: float = 0.0
    ml: float = 0.0
    embedding: float = 0.0
    fsm: float = 0.0
    llm: Optional[float] = None


class JourneyDecision(BaseModel):
    tenant_id: str
    call_id: str
    segment_id: str
    text: str
    stage: JourneyStage
    confidence: float
    classification_path: ClassificationPath
    pipeline_scores: PipelineScores
    llm_used: bool = False
    needs_review: bool = False
    reason: Optional[str] = None
    trace_id: str
    risk: Dict[str, Any] = Field(default_factory=dict)
    causal_insight: Dict[str, Any] = Field(default_factory=dict)
    next_best_action: Dict[str, Any] = Field(default_factory=dict)


class JourneyRequest(BaseModel):
    segments: List[EnrichedSegment]


class JourneyResponse(BaseModel):
    trace_id: str
    decisions: List[JourneyDecision]
    llm_usage_rate_estimate: float
