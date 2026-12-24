import asyncio
import json
import threading
from unittest.mock import Mock

import fakeredis
import pytest
from flask import Flask
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import CollectorRegistry, generate_latest
from redis.exceptions import ConnectionError as RedisConnectionError

from healthcheck import CheckRunner
from healthcheck.probes import KubernetesProbes
from healthcheck.redis import RedisCache
from healthcheck.telemetry import OpenTelemetry, Prometheus


def test_telemetry_records_executions_only_and_never_output():
    registry = CollectorRegistry()
    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader])
    exporter = InMemorySpanExporter()
    tracer = TracerProvider()
    tracer.add_span_processor(SimpleSpanProcessor(exporter))
    broken = Mock()
    broken.record.side_effect = RuntimeError("export unavailable")
    observers = [
        broken,
        Prometheus(registry),
        OpenTelemetry(meter_provider=meter, tracer_provider=tracer),
    ]
    states = iter([False, True])

    def db():
        return next(states), "private diagnostic"

    health = CheckRunner(checkers=[db], observers=observers, details_password="fixture")
    assert health.run()["failed_checks"] == ["db"]
    assert health.run()["failed_checks"] == ["db"]
    assert registry.get_sample_value("healthcheck_up", {"check": "db"}) == 0
    assert asyncio.run(health.run_fresh_async(include_details=True))["db"]["passed"]
    assert registry.get_sample_value("healthcheck_up", {"check": "db"}) == 1
    assert registry.get_sample_value("healthcheck_failures_total", {"check": "db"}) == 1
    assert registry.get_sample_value("healthcheck_duration_seconds_count", {"check": "db"}) == 2
    spans = exporter.get_finished_spans()
    assert [span.status.status_code.name for span in spans] == ["ERROR", "OK"]
    assert all(span.end_time >= span.start_time for span in spans)
    metrics = reader.get_metrics_data().resource_metrics[0].scope_metrics[0].metrics
    assert {m.name for m in metrics} == {"healthcheck.executions", "healthcheck.duration"}
    assert "private diagnostic" not in str(
        [generate_latest(registry), metrics, [s.to_json() for s in spans]]
    )
    tracer.shutdown()
    meter.shutdown()


def test_shared_cache_ttl_isolation_and_protected_reads():
    client = fakeredis.FakeRedis()
    shared = RedisCache(client, prefix="orders:prod")
    calls = []

    def db():
        calls.append(1)
        return True, "private diagnostic"

    def worker():
        return CheckRunner(checkers=[db], cache_handler=shared, details_password="fixture")

    worker().run()
    assert 0 < client.pttl("orders:prod:db") <= 27000
    assert b"private diagnostic" not in client.get("orders:prod:db")
    assert asyncio.run(worker().run_async())["results"][0]["output"] == "Password required"
    assert len(calls) == 1
    assert worker().run_fresh(include_details=True)["db"]["output"] == "private diagnostic"
    assert b"private diagnostic" not in client.get("orders:prod:db")
    client.set("orders:prod:db", "malformed")
    asyncio.run(worker().run_async())
    client.set("orders:prod:db", json.dumps({"checker": "db"}))
    worker().run()
    assert len(calls) == 4
    assert RedisCache(client, prefix="orders:dev").get("db") is None
    with pytest.raises(ValueError):
        RedisCache(client, prefix=" ")
    shared["never"] = {"expires": 0}
    assert client.get("orders:prod:never") is None


def test_redis_outage_and_nonblocking_async_cache():
    main = threading.get_ident()
    client = Mock()

    def unavailable(*args, **kwargs):
        assert threading.get_ident() != main
        raise RedisConnectionError()

    client.get.side_effect = client.set.side_effect = unavailable
    runner = CheckRunner(
        cache_handler=RedisCache(client, prefix="demo"), checkers=[lambda: (True, "ok")]
    )
    assert asyncio.run(runner.run_async())["status"] == "success"
    client.set.assert_called_once()


def test_kubernetes_probes_are_independent_and_uncached():
    ready = False

    def dependency():
        return ready, "secret"

    with pytest.raises(ValueError):
        KubernetesProbes()
    probes = KubernetesProbes(liveness=[], readiness=[dependency], startup=[dependency])
    app = Flask(__name__)
    probes.init_app(app, "/internal/")
    client = app.test_client()
    assert client.get("/internal/livez").data == b"ok"
    for path in ("readyz", "startupz"):
        response = client.get("/internal/" + path, headers={"Accept": "text/html"})
        assert (response.status_code, response.data) == (503, b"failed")
        assert response.cache_control.no_store
    ready = True
    assert client.get("/internal/readyz").status_code == 200


def test_async_and_django_probes():
    from django.conf import settings
    from django.test import RequestFactory
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    if not settings.configured:
        import django

        settings.configure(SECRET_KEY="test-only", ALLOWED_HOSTS=["testserver"])
        django.setup()
    (pattern,) = KubernetesProbes(liveness=[]).django_urls()
    assert pattern.callback(RequestFactory().get("/livez")).content == b"ok"

    async def remote():
        raise TimeoutError("private")

    app = FastAPI()
    KubernetesProbes(readiness=[remote]).init_app(app)

    async def exercise():
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            assert (await client.get("/readyz")).text == "failed"
            assert (await client.get("/startupz")).status_code == 404

    asyncio.run(exercise())
