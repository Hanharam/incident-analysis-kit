"""로그, 지표, 트레이스를 OTLP로 보낸다."""

import logging

from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.metrics import Observation
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.database import Database
from app.internal import demo

METRIC_INTERVAL_MS = 10_000

logger = logging.getLogger("ticket")
_providers: list = []


class _VersionSpans(SpanProcessor):
    """앱 버전은 실행 중 바뀌므로 리소스가 아니라 스팬마다 붙인다."""

    def on_start(self, span, parent_context=None):
        span.set_attribute("app_version", demo.current().app_version)


def _add_version(record: logging.LogRecord) -> bool:
    record.app_version = demo.current().app_version
    return True


def setup(app: FastAPI, database: Database) -> None:
    resource = Resource.create({"service.name": "ticket-api"})

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(_VersionSpans())
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(), schedule_delay_millis=2000))
    trace.set_tracer_provider(tracer_provider)

    reader = PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=METRIC_INTERVAL_MS)
    meter_provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(meter_provider)

    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(), schedule_delay_millis=2000)
    )
    handler = LoggingHandler(logger_provider=logger_provider)
    handler.addFilter(_add_version)
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    logger.addHandler(logging.StreamHandler())
    logger.propagate = False

    _providers.extend([tracer_provider, meter_provider, logger_provider])
    _gauges(meter_provider.get_meter("ticket-api"), database)

    FastAPIInstrumentor.instrument_app(app, excluded_urls="healthz", exclude_spans=["send", "receive"])
    HTTPXClientInstrumentor().instrument()
    PsycopgInstrumentor().instrument()


def _gauges(meter: metrics.Meter, database: Database) -> None:
    def gauge(name: str, read, description: str) -> None:
        meter.create_observable_gauge(
            name, callbacks=[lambda _options: [Observation(read())]], description=description
        )

    gauge("db_pool_in_use", database.in_use, "사용 중인 DB 연결 수")
    gauge("db_pool_max", lambda: database.pool_max, "DB 연결 최대치")
    gauge("db_pool_waiting", database.waiting, "DB 연결을 기다리는 요청 수")
    gauge("seats_sold", lambda: demo.current().seats_sold, "판매된 좌석 수")
    gauge("reservations_paid", lambda: demo.current().reservations_paid, "결제된 예매 건수")


def shutdown() -> None:
    for provider in _providers:
        provider.shutdown()
