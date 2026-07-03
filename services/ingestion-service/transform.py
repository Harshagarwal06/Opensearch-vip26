from schemas import CallDocument

def transform_to_speechcall(doc: CallDocument) -> dict:
    """
    Transforms the simplified CallDocument into the strict 1:1 legacy XML schema format.
    Fields not present in CallDocument are initialized with default values (empty string or 0).
    """
    
    # Base defaults for fields not in CallDocument
    output = {
        "File": f"audio_{doc.call_id}.wav",
        "WordLength": sum(len(seg.text.split()) for seg in doc.segments),
        "SumScores": 0.0,
        "IndexDate": doc.call_date,
        "StartTime": doc.call_date,
        "Duration": doc.duration_seconds or 0,
        "ANI": doc.ani or "",
        "DNIS": doc.dnis or "",
        "Direction": 1 if doc.direction == "inbound" else 2,
        "AgentPBXID": doc.agent_id,
        "AgentID": hash(doc.agent_id) % 10000,
        "Channel": 1,
        "Unit": 1,
        "SID": doc.call_id,
        "SiteID": "SITE_01",
        "Location": "LOCAL",
        "ScreenUnit": 1,
        "NumberOfHolds": doc.number_of_holds or 0,
        "NumberOfConferences": 0,
        "NumberOfTransfers": doc.number_of_transfers or 0,
        "TotalHoldTime": doc.total_hold_time or 0,
        "LocalStartTime": doc.call_date,
        "LocalStartDay": 1,
        "LocalStartWeek": 1,
        "LocalStartMonth": 1,
        "LocalStartYear": 2026,
        "WrapUpTime": 0,
        "SwitchCallID": doc.call_id,
        "SwitchID": 1,
        "Extension": "1001",
        "IsException": 0,
        "Name": doc.agent_id,
        "GroupsList": 1,
        "LocalEndTime": doc.call_date,
        "ContactID": doc.call_id,
        "AGENT_TALK_TIME_PERCENTAGE": 0.0,
        "TOTAL_AGENT_TALK_TIME": doc.total_agent_talk_time or 0,
        "CUSTOMER_TALK_TIME_PERCENTAGE": 0.0,
        "TOTAL_CUSTOMER_TALK_TIME": doc.total_customer_talk_time or 0,
        "SILENCE_TIME_PERCENTAGE": 0.0,
        "TOTAL_SILENCE_TIME": doc.silence_time or 0,
        "TALK_OVER_TIME_PERCENTAGE": 0.0,
        "TOTAL_TALK_OVER_TIME": 0,
        "NUM_AGENT_INITIATED_TALK_OVER_SEGMENTS": 0,
        "NUM_CUSTOMER_INITIATED_TALK_OVER_SEGMENTS": 0,
        "SID_KEY": doc.call_id,
        "OverallSentiment": doc.overall_sentiment,
        "PrimaryIntent": doc.primary_intent,
        "PrimaryTopic": doc.primary_topic,
        "ComplianceFlags": doc.compliance_flags,
        "QAScore": doc.qa_score,
        "FrustrationLevel": doc.frustration_level
    }
    
    # Calculate percentages if duration is available
    if output["Duration"] > 0:
        dur = float(output["Duration"])
        output["AGENT_TALK_TIME_PERCENTAGE"] = output["TOTAL_AGENT_TALK_TIME"] / dur
        output["CUSTOMER_TALK_TIME_PERCENTAGE"] = output["TOTAL_CUSTOMER_TALK_TIME"] / dur
        output["SILENCE_TIME_PERCENTAGE"] = output["TOTAL_SILENCE_TIME"] / dur
        
    # Append Custom Data (CD1-CD75) and PCD1-PCD15
    for i in range(1, 76):
        output[f"CD{i}"] = ""
    for i in range(1, 16):
        output[f"PCD{i}"] = ""
        
    # OpenSearch mapping allows us to add `segments` as nested 
    # to maintain the original speech text search logic.
    output["segments"] = [seg.dict() for seg in doc.segments]
    
    return output
