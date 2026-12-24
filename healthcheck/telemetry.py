"""Optional observers. Only names, boolean outcomes and seconds leave the runner."""

import time


class Prometheus:
    """Register once per registry and share the observer across runners."""

    def __init__(self, registry=None):
        from prometheus_client import REGISTRY, Counter, Gauge, Histogram

        target = REGISTRY if registry is None else registry
        self.status = Gauge(
            "healthcheck_up", "Last result, 1 for success", ["check"], registry=target
        )
        self.duration = Histogram(
            "healthcheck_duration_seconds", "Check execution time", ["check"], registry=target
        )
        self.failures = Counter(
            "healthcheck_failures", "Failed executions", ["check"], registry=target
        )

    def record(self, name, passed, seconds):
        self.status.labels(name).set(int(passed))
        self.duration.labels(name).observe(seconds)
        self.failures.labels(name).inc(int(not passed))


class OpenTelemetry:
    """Export metrics and timed spans through application-managed providers."""

    def __init__(self, *, meter_provider=None, tracer_provider=None):
        from opentelemetry import metrics, trace

        meter = metrics.get_meter("python-healthcheck", meter_provider=meter_provider)
        self.tracer = trace.get_tracer("python-healthcheck", tracer_provider=tracer_provider)
        self.duration = meter.create_histogram("healthcheck.duration", unit="s")
        self.executions = meter.create_counter("healthcheck.executions")

    def record(self, name, passed, seconds):
        from opentelemetry.trace import StatusCode

        attributes = {"healthcheck.name": name, "healthcheck.passed": bool(passed)}
        end = time.time_ns()
        span = self.tracer.start_span(
            "healthcheck.run",
            attributes=attributes,
            start_time=end - int(seconds * 1_000_000_000),
        )
        span.set_status(StatusCode.OK if passed else StatusCode.ERROR)
        span.end(end_time=end)
        self.duration.record(seconds, attributes)
        self.executions.add(1, attributes)
