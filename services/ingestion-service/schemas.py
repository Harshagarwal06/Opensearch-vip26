from pydantic import BaseModel, Field, model_validator
from typing import List, Optional
from enum import Enum


class SpeechSegment(BaseModel):
    speaker: str
    start_time: float
    end_time: float
    text: str
    gap_before: float = 0.0

class CallDocument(BaseModel):
    call_id: str
    agent_id: str
    customer_id: str
    call_date: str
    duration_seconds: Optional[int] = None
    direction: Optional[str] = None
    ani: Optional[str] = None
    dnis: Optional[str] = None
    total_agent_talk_time: Optional[int] = None
    total_customer_talk_time: Optional[int] = None
    silence_time: Optional[int] = None
    number_of_holds: Optional[int] = None
    number_of_transfers: Optional[int] = None
    total_hold_time: Optional[int] = None
    overall_sentiment: Optional[str] = "Neutral"
    primary_intent: Optional[str] = "Others"
    primary_topic: Optional[str] = "Others"
    compliance_flags: List[str] = []
    qa_score: float = 0.0
    frustration_level: str = "Low"
    segments: List[SpeechSegment] = []

    @model_validator(mode="after")
    def calculate_metrics(self) -> 'CallDocument':
        if not self.segments:
            return self
        
        sorted_segs = sorted(self.segments, key=lambda x: x.start_time)
        
        # If duration was not provided in metadata, fallback to max end time of all segments
        if self.duration_seconds is None or self.duration_seconds <= 0:
            end = max(s.end_time for s in sorted_segs)
            self.duration_seconds = int(end)
        
        # Calculate talk times accurately by merging overlapping segments per speaker
        def get_talk_time(speaker_name: str) -> float:
            spk_segs = [s for s in sorted_segs if s.speaker.lower() == speaker_name]
            if not spk_segs:
                return 0.0
            
            total = 0.0
            current_start = spk_segs[0].start_time
            current_end = spk_segs[0].end_time
            
            for s in spk_segs[1:]:
                if s.start_time <= current_end:
                    current_end = max(current_end, s.end_time)
                else:
                    total += (current_end - current_start)
                    current_start = s.start_time
                    current_end = s.end_time
            total += (current_end - current_start)
            return total

        self.total_agent_talk_time = int(get_talk_time("agent"))
        self.total_customer_talk_time = int(get_talk_time("customer"))
        
        # Calculate total absolute silence time by merging ALL segments into one timeline
        # Silence = (Total Duration) - (Total Speech Time of merged segments)
        current_start = sorted_segs[0].start_time
        current_end = sorted_segs[0].end_time
        total_speech_time = 0.0
        
        for s in sorted_segs[1:]:
            if s.start_time <= current_end:
                current_end = max(current_end, s.end_time)
            else:
                total_speech_time += (current_end - current_start)
                current_start = s.start_time
                current_end = s.end_time
        total_speech_time += (current_end - current_start)
        
        # Calculate accurate silence taking into account trailing silence at the end of the call
        self.silence_time = max(0, int(self.duration_seconds - total_speech_time))
        
        # We also need gap_before for the UI spacing to work
        sorted_segs[0].gap_before = sorted_segs[0].start_time
        max_end_so_far = sorted_segs[0].end_time
        for s in sorted_segs[1:]:
            if s.start_time > max_end_so_far:
                s.gap_before = s.start_time - max_end_so_far
            else:
                s.gap_before = 0.0
            max_end_so_far = max(max_end_so_far, s.end_time)
        
        return self
