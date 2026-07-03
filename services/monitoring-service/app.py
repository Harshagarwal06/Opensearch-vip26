"""FastAPI monitoring service exposing drift, alert, and retraining endpoints."""
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

from config import PORT
from drift.detector import embedding_drift_score, cluster_drift_score
from alerts.spike_detector import unknown_spike_ratio, negative_spike_ratio
from retraining.trigger import should_trigger_retraining
from utils.logger import get_logger

logger = get_logger()  # pylint: disable=invalid-name
app = FastAPI()  # pylint: disable=invalid-name


class DriftRequest(BaseModel):
    """Request body for drift and alert endpoints."""

    baseline_mean: list = []
    current_vectors: list = []
    baseline_cluster_dist: list = []
    current_cluster_ids: list = []
    sentiments: list = []


@app.post("/drift/run")
def run_drift(req: DriftRequest):
    """Compute embedding and cluster drift and determine if retraining is needed."""
    emb = embedding_drift_score(req.baseline_mean, req.current_vectors)
    clu = cluster_drift_score(req.baseline_cluster_dist, req.current_cluster_ids)
    trig = should_trigger_retraining(emb, clu)
    logger.info("drift_run", extra={"event": "drift_run"})
    return {"embedding_drift": emb, "cluster_drift": clu, "trigger_retraining": trig}


@app.post("/alerts/run")
def run_alerts(req: DriftRequest):
    """Return unknown and negative spike ratios for the current batch."""
    return {
        "unknown_spike_ratio": unknown_spike_ratio(req.current_cluster_ids),
        "negative_spike_ratio": negative_spike_ratio(req.sentiments)
    }


@app.post("/retraining/trigger")
def trigger(payload: dict):
    """Accept a retraining trigger payload and log the event."""
    logger.info("retraining_triggered", extra={"event": "retraining_triggered"})
    return {"status": "accepted", "payload": payload}


@app.get("/health")
def health():
    """Return service health status."""
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
