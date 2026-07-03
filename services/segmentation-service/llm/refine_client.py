import requests
from config import LLM_REFINE_URL, MAX_LLM_BATCH_SIZE, ENABLE_LLM_REFINEMENT, HTTP_TIMEOUT_SEC, LLM_RETRIES
from utils.retry import retry

def _call(payload):
    res = requests.post(LLM_REFINE_URL, json=payload, timeout=HTTP_TIMEOUT_SEC)
    res.raise_for_status()
    return res.json()

def refine_same_call(call_id, low_conf_segments):
    if not ENABLE_LLM_REFINEMENT or not low_conf_segments:
        return {}
    payload = {
        'call_id': call_id,
        'segments': [
            {'id': s['refine_id'], 'text': s['segment'], 'start': s.get('start'), 'end': s.get('end')}
            for s in low_conf_segments[:MAX_LLM_BATCH_SIZE]
        ]
    }
    try:
        data = retry(lambda: _call(payload), retries=LLM_RETRIES)
        return {str(item['id']): item['refined'] for item in data.get('segments', [])}
    except Exception:
        return {}
