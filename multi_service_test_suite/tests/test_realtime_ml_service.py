from common.assertions import assert_status, assert_prediction_response, assert_json_has_keys
from common.schemas import REALTIME_ML_REQUEST

def test_realtime_ml_predict(clients):
    r = clients["realtime_ml_service"].post("/realtime-ml/predict", json=REALTIME_ML_REQUEST)
    assert_status(r)
    assert_prediction_response(r.json())

def test_realtime_ml_drift_check(clients):
    r = clients["realtime_ml_service"].post("/realtime-ml/drift/check", json=REALTIME_ML_REQUEST)
    assert_status(r)
    body = r.json()
    assert_json_has_keys(body, ["drift_detected", "score"])
    assert isinstance(body["drift_detected"], bool)
