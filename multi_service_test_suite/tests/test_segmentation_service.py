from common.assertions import assert_status, assert_json_has_keys, assert_segment_response, assert_dragonflag
from common.polling import poll_until
from common.schemas import SEGMENT_REQUEST, BATCH_SEGMENT_REQUEST

def test_segmentation_sync(clients):
    r = clients["segmentation_service"].post("/segmentation/segment", json=SEGMENT_REQUEST)
    assert_status(r)
    assert_segment_response(r.json())

def test_segmentation_batch(clients):
    r = clients["segmentation_service"].post("/segmentation/segment/batch", json=BATCH_SEGMENT_REQUEST)
    assert_status(r)
    body = r.json()
    assert_json_has_keys(body, ["results"])
    assert len(body["results"]) == len(BATCH_SEGMENT_REQUEST["records"])

def test_segmentation_explain(clients):
    r = clients["segmentation_service"].post("/segmentation/segment/explain", json=SEGMENT_REQUEST)
    assert_status(r)
    body = r.json()
    assert_segment_response(body)
    assert "top_features" in body

def test_segmentation_async_dragonflag_lifecycle(clients):
    create = clients["segmentation_service"].post("/segmentation/segment/async", json=SEGMENT_REQUEST)
    assert_status(create)
    job_id = create.json()["job_id"]

    def get_status():
        resp = clients["segmentation_service"].get(f"/segmentation/jobs/{job_id}")
        assert_status(resp)
        return resp.json()

    final = poll_until(get_status, lambda x: x["dragonflag"] in {"COMPLETED", "FAILED"}, timeout_seconds=10)
    assert_dragonflag(final["dragonflag"])
    assert final["dragonflag"] == "COMPLETED"

    result = clients["segmentation_service"].get(f"/segmentation/jobs/{job_id}/result")
    assert_status(result)
    result_body = result.json()
    assert result_body["dragonflag"] == "COMPLETED"
    assert_segment_response(result_body["result"])
