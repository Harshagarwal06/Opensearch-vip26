import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PAIRS=[
 ('common/error-envelope','ErrorEnvelope'),
 ('events/call-segments','CallSegmentEvent'),
 ('events/call-transcripts','CallTranscriptEvent'),
 ('events/dlq-envelope','DlqEnvelope'),
 ('events/intelligent-segments','IntelligentSegmentEvent'),
 ('events/llm-results','LlmResultEvent'),
 ('events/llm-tasks','LlmTaskEvent'),
 ('events/ml-enriched-segments','MlEnrichedSegmentEvent'),
 ('http/drift-run.request','DriftRunRequest'),
 ('http/ingest-batch.request','IngestBatchRequest'),
 ('http/ingest-call.request','IngestCallRequest'),
 ('http/search.request','SearchRequest')
]

def load(rel):
    return json.loads((ROOT/rel).read_text(encoding='utf-8'))
errors=[]
for rel, name in PAIRS:
    v1=load(f'{rel}/v1/schema.avsc'); v2=load(f'{rel}/v2/schema.avsc')
    if v1['name']!=name or v2['name']!=name:
        errors.append(f'{rel}: name mismatch'); continue
    f1={f['name']:f for f in v1['fields']}; f2={f['name']:f for f in v2['fields']}
    for k,v in f1.items():
        if k not in f2:
            errors.append(f'{rel}: missing v1 field {k}'); continue
        if json.dumps(v['type'],sort_keys=True)!=json.dumps(f2[k]['type'],sort_keys=True):
            errors.append(f'{rel}: incompatible type change for {k}')
    for k,v in f2.items():
        if k in f1: continue
        t=v.get('type'); optional=isinstance(t,list) and 'null' in t
        if 'default' not in v and not optional:
            errors.append(f'{rel}: new field {k} must be defaulted/optional')
if errors:
    print('Compatibility check FAILED')
    for e in errors:
        print(' -', e)
    sys.exit(1)
print('Compatibility check PASSED')
