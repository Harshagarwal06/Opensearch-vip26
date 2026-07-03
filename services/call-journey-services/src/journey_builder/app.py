from fastapi import FastAPI

from journey_builder.config import settings
from journey_builder.models import JourneyRequest, JourneyResponse
from journey_builder.orchestrator import build_default_orchestrator
from observability.async_tracing import async_span
from observability.fastapi_middleware import TraceContextMiddleware
from observability.logging_config import configure_logging
from observability.otel_setup import setup_otel
from observability.trace_store import get_trace_context

logger = configure_logging(service_name=settings.service_name, level=settings.log_level)

app = FastAPI(title="Journey Builder Service", version="2.0.0")
app.add_middleware(TraceContextMiddleware)
setup_otel(service_name=settings.service_name, instrument_fastapi_app=app)

orchestrator = build_default_orchestrator()


@app.on_event("startup")
async def startup():
    async with async_span("journey.startup"):
        await orchestrator.kafka.start()


@app.on_event("shutdown")
async def shutdown():
    async with async_span("journey.shutdown"):
        await orchestrator.kafka.stop()


@app.get("/health")
def health():
    ctx = get_trace_context()
    logger.info("health_check")
    return {"status": "ok", "service": settings.service_name, "trace_id": ctx.trace_id, "span_id": ctx.span_id}


@app.post("/journey", response_model=JourneyResponse)
async def build_journey(req: JourneyRequest):
    async with async_span("journey.build", segment_count=len(req.segments)):
        decisions = await orchestrator.process_segments(req.segments)
        return JourneyResponse(
            trace_id=get_trace_context().trace_id,
            decisions=decisions,
            llm_usage_rate_estimate=orchestrator.llm_budget.current_rate(),
        )
