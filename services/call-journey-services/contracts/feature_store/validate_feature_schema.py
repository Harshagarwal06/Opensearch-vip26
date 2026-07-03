from pathlib import Path
import json
from jsonschema import Draft202012Validator

schema = json.loads((Path(__file__).parent / "feature_store_schema.json").read_text())
payload = {"tenant_id":"tenantA", "key":"journey:call1:seg1", "value":{"stage":"customer_concern"}, "ttl":3600}
errors = list(Draft202012Validator(schema).iter_errors(payload))
if errors:
    for error in errors:
        print(error.message)
    raise SystemExit(1)
print("feature_store_schema_validation=OK")
