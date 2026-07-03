import datetime
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, List

from schemas import CallDocument, SpeechSegment


@dataclass
class Utterance:
    speaker: str
    start_time: float
    end_time: float
    text: str


class TranscriptParser(ABC):
    @abstractmethod
    def supports(self, input_node: Any) -> bool:
        pass

    @abstractmethod
    def parse(self, input_node: Any) -> List[Utterance]:
        pass


def normalize_speaker(raw_speaker: Any) -> str:
    speaker = str(raw_speaker or "").strip().lower()
    if speaker in {"agent", "a"}:
        return "agent"
    if speaker in {"customer", "caller", "b"}:
        return "customer"
    return "unknown"


class AssemblyUtteranceParser(TranscriptParser):
    def supports(self, input_node: Any) -> bool:
        return isinstance(input_node, dict) and isinstance(input_node.get("utterances"), list)

    def parse(self, input_node: Any) -> List[Utterance]:
        parsed: List[Utterance] = []
        utterances = input_node.get("utterances", [])
        speaker_role_map = {}
        role_order = ["AGENT", "CUSTOMER"]

        def resolve_role(raw_speaker: Any) -> str:
            key = str(raw_speaker or "")
            if key not in speaker_role_map:
                idx = len(speaker_role_map)
                speaker_role_map[key] = role_order[idx] if idx < len(role_order) else "UNKNOWN"
            return speaker_role_map[key]

        for item in utterances:
            if not isinstance(item, dict):
                continue
            start = item.get("start")
            end = item.get("end")
            text = str(item.get("text") or "").strip()
            if start is None or end is None or not text:
                continue
            parsed.append(
                Utterance(
                    speaker=resolve_role(item.get("speaker")).lower(),
                    start_time=float(start) / 1000.0,
                    end_time=float(end) / 1000.0,
                    text=text,
                )
            )
        return parsed


class PlainTextTimeVerbatimsParser(TranscriptParser):
    def supports(self, input_node: Any) -> bool:
        if not isinstance(input_node, dict):
            return False
        plain_text_time = input_node.get("plainTextTime")
        return isinstance(plain_text_time, dict) and isinstance(plain_text_time.get("verbatims"), list)

    def parse(self, input_node: Any) -> List[Utterance]:
        parsed: List[Utterance] = []
        verbatims = input_node.get("plainTextTime", {}).get("verbatims", [])

        current_speaker = None
        current_text = []
        current_start = 0.0
        current_end = 0.0

        for item in verbatims:
            if not isinstance(item, dict):
                continue
            
            # Normalize speaker and text
            speaker = normalize_speaker(item.get("sp"))
            start = float(item.get("s", 0)) / 1000.0
            end = float(item.get("e", 0)) / 1000.0
            text = str(item.get("w") or "").strip()
            if not text:
                continue

            if speaker != current_speaker:
                if current_speaker is not None and current_text:
                    parsed.append(Utterance(
                        speaker=current_speaker,
                        start_time=current_start,
                        end_time=current_end,
                        text=" ".join(current_text)
                    ))
                current_speaker = speaker
                current_start = start
                current_text = [text]
            else:
                current_text.append(text)
            
            current_end = end

        if current_speaker is not None and current_text:
            parsed.append(Utterance(
                speaker=current_speaker,
                start_time=current_start,
                end_time=current_end,
                text=" ".join(current_text)
            ))

        return parsed


class DetailedWordsParser(TranscriptParser):
    def supports(self, input_node: Any) -> bool:
        if not isinstance(input_node, dict):
            return False
        transcript_detailed = input_node.get("transcript_detailed")
        return isinstance(transcript_detailed, dict) and isinstance(transcript_detailed.get("words"), list)

    def parse(self, input_node: Any) -> List[Utterance]:
        parsed: List[Utterance] = []
        words = input_node.get("transcript_detailed", {}).get("words", [])
        
        # This format is word-by-word, we need to group them into utterances/sentences
        current_speaker = None
        current_utterance_text = []
        current_start = None
        current_end = None
        
        for item in words:
            speaker = normalize_speaker(item.get("sp"))
            start = float(item.get("s", 0)) / 1000.0
            end = float(item.get("e", 0)) / 1000.0
            text = str(item.get("w", "")).strip()
            
            if speaker != current_speaker:
                # Save previous
                if current_speaker and current_utterance_text:
                    parsed.append(Utterance(
                        speaker=current_speaker,
                        start_time=current_start,
                        end_time=current_end,
                        text=" ".join(current_utterance_text)
                    ))
                
                # Reset for new
                current_speaker = speaker
                current_start = start
                current_utterance_text = [text]
            else:
                current_utterance_text.append(text)
            
            current_end = end
            
        # Add last one
        if current_speaker and current_utterance_text:
            parsed.append(Utterance(
                speaker=current_speaker,
                start_time=current_start,
                end_time=current_end,
                text=" ".join(current_utterance_text)
            ))
            
        return parsed


class TranscriptParserSelector:
    def __init__(self):
        self.parsers: List[TranscriptParser] = [
            DetailedWordsParser(),
            PlainTextTimeVerbatimsParser(),
            AssemblyUtteranceParser(),
        ]

    def select(self, input_node: Any) -> TranscriptParser:
        for parser in self.parsers:
            if parser.supports(input_node):
                return parser
        raise ValueError("Unsupported transcript JSON format")


def build_call_document(
    utterances: List[Utterance],
    call_id: str,
    agent_id: str = "unknown_agent",
    customer_id: str = "unknown_customer",
    call_date: str = "1970-01-01T00:00:00Z",
    direction: str = "inbound",
    ani: str = "",
    dnis: str = "",
    number_of_holds: int = None,
    number_of_transfers: int = None,
    total_hold_time: int = None,
    duration_seconds: int = None,
) -> CallDocument:
    segments = [
        SpeechSegment(
            speaker=u.speaker,
            start_time=u.start_time,
            end_time=u.end_time,
            text=u.text,
        )
        for u in sorted(utterances, key=lambda x: x.start_time)
    ]

    return CallDocument(
        call_id=call_id,
        agent_id=agent_id,
        customer_id=customer_id,
        call_date=call_date,
        direction=direction,
        ani=ani,
        dnis=dnis,
        number_of_holds=number_of_holds,
        number_of_transfers=number_of_transfers,
        total_hold_time=total_hold_time,
        duration_seconds=duration_seconds,
        segments=segments,
    )


def parse_transcript_json(input_node: Any) -> List[Utterance]:
    selector = TranscriptParserSelector()
    parser = selector.select(input_node)
    return parser.parse(input_node)


def parse_json_transcript_to_call_doc(transcript_data: Any, fallback_call_id: str = "unknown_call") -> CallDocument:
    if not isinstance(transcript_data, dict):
        raise ValueError("JSON transcript must be an object")

    utterances = parse_transcript_json(transcript_data)
    metadata = transcript_data.get("metadata") if isinstance(transcript_data.get("metadata"), dict) else {}

    call_id = str(
        metadata.get("ContactID")
        or metadata.get("Contact_id")
        or metadata.get("transaction_id")
        or transcript_data.get("mediaId")
        or fallback_call_id
    )
    # Robust extraction of agent and customer IDs from metadata or top level
    agent_id = str(
        metadata.get("AgentName") or 
        metadata.get("Agent_name") or 
        metadata.get("EmployeeName") or 
        metadata.get("AgentID") or 
        metadata.get("AgentPBXID") or 
        metadata.get("Agent") or 
        metadata.get("User_name") or 
        transcript_data.get("agent_id") or 
        "Unknown"
    )
    if "HostAdmin" in agent_id:
        agent_id = "HostAdmin"
        
    customer_id = str(
        metadata.get("CustomerID") or 
        metadata.get("Customer_id") or 
        metadata.get("Personal_id") or 
        metadata.get("org_id") or 
        metadata.get("Customer_name") or 
        transcript_data.get("customer_id") or 
        "Unknown"
    )
    call_date = str(
        transcript_data.get("dateCreated")
        or metadata.get("AUDIO_START_TIME")
        or datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    )
    direction_raw = str(metadata.get("Direction") or "").strip().lower()
    direction = "inbound" if direction_raw in {"0", "inbound", "in"} else "outbound"
    ani = str(metadata.get("Ani") or "")
    dnis = str(metadata.get("Dnis") or "")
    
    def safe_int(val):
        try:
            return int(val) if val is not None and val != "" else None
        except ValueError:
            return None

    number_of_holds = safe_int(metadata.get("Number_of_holds"))
    number_of_transfers = safe_int(metadata.get("Number_of_transfers"))
    total_hold_time = safe_int(metadata.get("Total_hold_time"))
    duration_seconds = safe_int(metadata.get("Duration_seconds"))

    return build_call_document(
        utterances=utterances,
        call_id=call_id,
        agent_id=agent_id,
        customer_id=customer_id,
        call_date=call_date,
        direction=direction,
        ani=ani,
        dnis=dnis,
        number_of_holds=number_of_holds,
        number_of_transfers=number_of_transfers,
        total_hold_time=total_hold_time,
        duration_seconds=duration_seconds,
    )


def parse_raw_text(text: str) -> CallDocument:
    """
    Parses an unstructured text file into a structured CallDocument.
    """
    doc_data = {
        "call_id": "unknown_call",
        "agent_id": "unknown_agent",
        "customer_id": "unknown_customer",
        "call_date": "1970-01-01T00:00:00Z",
        "direction": "inbound",
        "ani": "",
        "dnis": "",
    }

    patterns = {
        "call_id": r"CALL_ID:\s*(.*)",
        "agent_id": r"AGENT_ID:\s*(.*)",
        "customer_id": r"CUSTOMER_ID:\s*(.*)",
        "call_date": r"DATE:\s*(.*)",
        "direction": r"DIRECTION:\s*(.*)",
        "ani": r"ANI:\s*(.*)",
        "dnis": r"DNIS:\s*(.*)",
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            doc_data[key] = match.group(1).strip()

    segment_pattern = r"\[(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})\]\s*([^:]+):\s*(.*)"

    def time_to_sec(t_str: str) -> float:
        m, s = map(int, t_str.split(":"))
        return float(m * 60 + s)

    utterances: List[Utterance] = []
    for match in re.finditer(segment_pattern, text):
        utterances.append(
            Utterance(
                speaker=normalize_speaker(match.group(3)),
                start_time=time_to_sec(match.group(1)),
                end_time=time_to_sec(match.group(2)),
                text=match.group(4).strip(),
            )
        )

    return build_call_document(
        utterances=utterances,
        call_id=doc_data["call_id"],
        agent_id=doc_data["agent_id"],
        customer_id=doc_data["customer_id"],
        call_date=doc_data["call_date"],
        direction=doc_data["direction"],
        ani=doc_data["ani"],
        dnis=doc_data["dnis"],
    )


def parse_uploaded_file(file_name: str, content: bytes) -> CallDocument:
    file_name_l = (file_name or "").lower()
    if file_name_l.endswith(".json"):
        payload = json.loads(content.decode("utf-8"))
        return parse_json_transcript_to_call_doc(payload)
    if file_name_l.endswith(".txt"):
        return parse_raw_text(content.decode("utf-8"))
    raise ValueError("Unsupported file type. Upload .txt or .json, or use /upload_wav for .wav files.")
