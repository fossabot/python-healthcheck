# Operations

Install only what you need. For example, `python -m pip install ".[fastapi,redis,prometheus]"`
includes the FastAPI dashboard, Redis backend and Prometheus client.
All examples below use an existing check function named `db_check`.

## Shared Redis cache

```python
import os

from redis import Redis

from healthcheck import CheckRunner
from healthcheck.redis import RedisCache

client = Redis.from_url(os.environ["REDIS_URL"], socket_connect_timeout=0.5, socket_timeout=0.5)
cache = RedisCache(client, prefix="orders:production:public:v1")
runner = CheckRunner(checkers=[db_check], cache_handler=cache, success_ttl=30, failed_ttl=5)
```

Use a private Redis instance and a distinct prefix for each service, environment,
check set and access policy. Use TLS for remote connections. Each result is JSON
and expires with its own TTL. If Redis is unavailable, checks run locally and
failed cache writes do not change their outcome. The async runner moves client
access to worker threads. Pass a synchronous client even when using FastAPI.

Protected checks only write redacted output. Unlocked requests and fresh runs
bypass Redis. Never pass a privileged diagnostic snapshot to a public cache.

## Metrics and traces

```python
from prometheus_client import CollectorRegistry, generate_latest

from healthcheck import CheckRunner
from healthcheck.telemetry import OpenTelemetry, Prometheus

registry = CollectorRegistry()
observers = [Prometheus(registry), OpenTelemetry()]
runner = CheckRunner(checkers=[db_check], observers=observers)
runner.run()
print(generate_latest(registry).decode())
```

Register one Prometheus observer per registry. Expose the registry through
your application's internal metrics endpoint. `healthcheck_up` records the
last outcome, `healthcheck_duration_seconds` is a histogram and
`healthcheck_failures_total` counts failures. The `check` label is the
function name. Keep it stable and free of personal data.

OpenTelemetry uses your application's configured meter and tracer providers.
Without SDK providers the API does not export data. Pass `meter_provider`
and `tracer_provider` explicitly if needed. Each execution produces a
`healthcheck.run` span, a `healthcheck.duration` measurement in seconds
and a `healthcheck.executions` count. Only check names and pass flags are
attached by the library. Cached reads do not increment execution metrics.

## Kubernetes probes

```python
from healthcheck.probes import KubernetesProbes

probes = KubernetesProbes(
    liveness=[],
    readiness=[db_check],
    startup=[initialization_check],
)
probes.init_app(app)
```

For Django, append `probes.django_urls()` to `urlpatterns` instead.
Only configured groups have routes. An empty list passes when the process
can serve the request. Keep external dependencies out of liveness so a
database outage does not restart every worker. Set timeouts in checks.

```yaml
# Container configuration
livenessProbe:
  httpGet: {path: /livez, port: 8000}
  periodSeconds: 10
readinessProbe:
  httpGet: {path: /readyz, port: 8000}
  periodSeconds: 5
  timeoutSeconds: 2
startupProbe:
  httpGet: {path: /startupz, port: 8000}
  periodSeconds: 2
  failureThreshold: 30
```

Probes bypass caches and return plain text with HTTP 200 or 503. They never
return diagnostic output. Keep them on internal routes. No Kubernetes client,
cluster credentials or additional runtime dependency is required.
