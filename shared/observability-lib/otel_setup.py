import logging

log = logging.getLogger(__name__)


def setup_otel(service_name: str, otlp_endpoint: str | None = None, instrument_fastapi_app=None) -> bool:
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    except Exception as exc:
        log.info("otel_not_configured_missing_dependency", extra={"error": str(exc)})
        return False

    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=otlp_endpoint) if otlp_endpoint else OTLPSpanExporter()
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    if instrument_fastapi_app is not None:
        FastAPIInstrumentor.instrument_app(instrument_fastapi_app)
    return True
