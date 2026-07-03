"""Feature Store service: exposes cluster centroids and feature retrieval endpoints."""
from fastapi import FastAPI
from api import router  # pylint: disable=import-error

app = FastAPI(title="Enterprise Feature Store")  # pylint: disable=invalid-name
app.include_router(router)


@app.get("/health")
def health():
    """Return service health status."""
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9000)
