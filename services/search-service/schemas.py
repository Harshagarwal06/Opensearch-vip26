"""Pydantic schemas for the api-gateway service."""
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator


class SpeechSegment(BaseModel):
    """A single speaker turn within a call."""
    speaker: str
    start_time: float
    end_time: float
    text: str
    gap_before: float = 0.0

class SpeechChunk(BaseModel):
    """A semantic chunk of a call with an optional embedding vector."""
    end_time: float
    text: str
    embedding: Optional[List[float]] = None

class CallDocument(BaseModel):
    """Full call document including segments, enrichment metadata and computed metrics."""
    call_id: str = Field(...)
    agent_id: str = Field(..., min_length=1)
    customer_id: str = Field(..., min_length=1)
    call_date: str = Field(...)
    duration_seconds: Optional[int] = Field(None)
    direction: Optional[str] = Field(None)
    ani: Optional[str] = Field(None)
    dnis: Optional[str] = Field(None)
    total_agent_talk_time: Optional[int] = Field(None)
    total_customer_talk_time: Optional[int] = Field(None)
    silence_time: Optional[int] = Field(None)
    number_of_holds: Optional[int] = Field(None)
    number_of_transfers: Optional[int] = Field(None)
    total_hold_time: Optional[int] = Field(None)
    overall_sentiment: Optional[str] = Field("Neutral")
    primary_intent: Optional[str] = Field("Others")
    primary_topic: Optional[str] = Field("Others")
    compliance_flags: List[str] = Field(default_factory=list)
    qa_score: float = Field(0.0)
    frustration_level: str = Field("Low")
    segments: List[SpeechSegment] = Field(default_factory=list)
    chunks: List[SpeechChunk] = Field(default_factory=list)

    @model_validator(mode="after")
    def calculate_metrics(self) -> 'CallDocument':
        """Compute duration, talk times and silence from segments after validation."""
        if not self.segments:
            return self

        sorted_segs = sorted(self.segments, key=lambda x: x.start_time)

        # Calculate overall duration (from 0 to the absolute end)
        if self.duration_seconds is None or self.duration_seconds <= 0:
            end = max(s.end_time for s in sorted_segs)
            self.duration_seconds = int(end)

        # Calculate talk times
        agent_tt = sum(s.end_time - s.start_time for s in sorted_segs if s.speaker.lower() == "agent")
        cust_tt = sum(s.end_time - s.start_time for s in sorted_segs if s.speaker.lower() == "customer")
        self.total_agent_talk_time = int(agent_tt)
        self.total_customer_talk_time = int(cust_tt)

        # Calculate silence time (initial gap + gaps between segments) and assign segment gap_before
        sorted_segs[0].gap_before = sorted_segs[0].start_time
        silence = sorted_segs[0].start_time

        for i in range(1, len(sorted_segs)):
            prev_seg = sorted_segs[i-1]
            seg = sorted_segs[i]
            gap = max(0.0, seg.start_time - prev_seg.end_time)
            seg.gap_before = gap
            silence += gap

        self.silence_time = int(silence)

        return self

class FilterConstraint(BaseModel):
    """A single filter condition applied to a search query."""
    label: str = Field(default="")
    field: str
    operator: str
    value: str

class SearchRequest(BaseModel):
    """Request body for call search endpoints."""
    bypass_cache: bool = False
    text_query: Optional[str] = None
    filters: Optional[List[FilterConstraint]] = None
    expression: Optional[str] = None
    agent_ids: Optional[List[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    duration_min: Optional[int] = None
    duration_max: Optional[int] = None
    direction: Optional[str] = None
    ani: Optional[str] = None
    dnis: Optional[str] = None
    total_agent_talk_time_min: Optional[int] = None
    total_agent_talk_time_max: Optional[int] = None
    total_customer_talk_time_min: Optional[int] = None
    total_customer_talk_time_max: Optional[int] = None
    silence_time_min: Optional[int] = None
    silence_time_max: Optional[int] = None
    segment_gap_min: Optional[float] = None
    segment_gap_max: Optional[float] = None
    contact_ids: Optional[List[str]] = None
    holds_min: Optional[int] = None
    holds_max: Optional[int] = None
    transfers_min: Optional[int] = None
    transfers_max: Optional[int] = None
    hold_time_min: Optional[int] = None
    hold_time_max: Optional[int] = None

    # Enrichment fields (for root-level filtering if needed)
    overall_sentiment: Optional[str] = None
    primary_intent: Optional[str] = None
    primary_topic: Optional[str] = None
    frustration_level: Optional[str] = None
    qa_score_min: Optional[float] = None
    qa_score_max: Optional[float] = None
    compliance_flags: Optional[List[str]] = None
    # Pagination
    page: Optional[int] = Field(None, ge=1, description="1-based page number (default: 1)")
    page_size: Optional[int] = Field(None, ge=1, le=1000, description="Results per page (default: 100, max: 1000)")
    search_after: Optional[List] = Field(None, description="OpenSearch search_after cursor for deep pagination")

class AutocompleteRequest(BaseModel):
    """Request body for autocomplete suggestions."""
    prefix: str = Field(..., description="The partial string to autocomplete")

# Default Seed Data - Removed as requested
SEED_CALLS = []
