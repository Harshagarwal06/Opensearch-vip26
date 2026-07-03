import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
errors=[]
for p in ROOT.rglob('*.avsc'):
    data=json.loads(p.read_text(encoding='utf-8'))
    for key in ('type','name','fields'):
        if key not in data:
            errors.append(f"{p}: missing {key}")
    if data.get('type') != 'record':
        errors.append(f"{p}: expected top-level record")
    if not isinstance(data.get('fields'), list):
        errors.append(f"{p}: fields must be a list")
if errors:
    print('Schema validation FAILED')
    for e in errors:
        print(' -', e)
    sys.exit(1)
print('Schema validation PASSED')
