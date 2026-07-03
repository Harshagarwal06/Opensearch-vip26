"""FastAPI refinement endpoint for the llm-service."""
import uvicorn
from fastapi import FastAPI

app = FastAPI()  # pylint: disable=invalid-name


@app.post("/refine")
def refine(payload: dict):
    """Refine the segments in *payload* and return cleaned results."""
    segments = payload.get("segments", [])
    return {"segments": [{"id": s["id"], "refined": s["text"]} for s in segments]}


@app.get("/health")
def health():
    """Return service health status."""
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
