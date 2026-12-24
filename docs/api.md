# API reference

[Getting started](index.md) · [Web examples](../README.md#web-integrations) · [Operations](operations.md)

## Standalone runner

Import `CheckRunner` from `healthcheck`. Each check is a function with no required
arguments that returns `(passed, output)`. Use a boolean and a JSON-serializable
value. Function names identify checks in reports, caches and metrics.

| Method | Result |
| --- | --- |
| `add_check(func)` | Register a check in execution order. |
| `run()` | Return a snapshot of synchronous checks, using the cache when enabled. |
| `await run_async()` | Return the same snapshot for async or mixed checks. Synchronous checks run in worker threads. |
| `run_check(checker)` | Execute one synchronous check and return its raw result. |
| `run_fresh(success_ttl=None, *, include_details=False)` | Run all checks without reading or writing the cache. Return raw results keyed by check name. |
| `await run_fresh_async(success_ttl=None, *, include_details=False)` | Run fresh async or mixed checks and return the same mapping. |

Snapshots contain `status`, `timestamp`, `summary`, `failed_checks` and
`results`. Failures appear first. The summary adds the durations of individual
checks, including cached results. See the [JSON example](../README.md#json-api).

### Constructor options

These keyword arguments also apply to `HealthCheck`.

| Argument | Default | Behavior |
| --- | --- | --- |
| `checkers` | `None` | Initial list of checks. |
| `cache` | `True` | Set to `False` to bypass in-memory and external caches. |
| `success_ttl`, `failed_ttl` | `27`, `9` | Seconds to retain passing and failing results, respectively. |
| `cache_handler` | `None` | Callable returning a mapping with `get` and item assignment. |
| `details_password` | `None` | Nonempty password to protect check output. Metadata stays public. |
| `observers` | `()` | Observers implementing `record(name, passed, seconds)`. |
| `log_on_failure` | `True` | Log failures during normal execution. |
| `exception_handler` | `basic_exception_handler` | Receives the checker and exception class and returns a result pair. |

`details_protected` indicates whether a password is configured.
`details_authorized` is true during an unlocked request or a trusted fresh
run. Use `include_details=True` only in trusted jobs. Never store those
results in a public cache.

### Helpers

- `healthcheck.format_results(results.values())` converts a fresh result mapping into a snapshot.
- `healthcheck.discover_version(source)` searches a file or directory for a static version string and returns `None` if no version is found.

## Web adapters

`healthcheck.HealthCheck` extends `CheckRunner`. Use `HealthCheck(app, path)`
or call `init_app(app, path)` later for Flask and FastAPI. In Django, pass
`health.as_django_view()` to `path()`. FastAPI supports async checks.
Flask and Django use synchronous checks.

| Option | Purpose |
| --- | --- |
| `success_status`, `failed_status` | HTTP codes for passing and failing snapshots. Defaults are 200 and 500. |
| `success_headers`, `failed_headers` | Response headers or callbacks returning headers. |
| `success_handler`, `failed_handler` | Override the JSON response with a callable receiving the result list. |
| `application` | Callback returning a mapping of public application metadata. |
| `version_source` | File or directory for version discovery. |
| `nonce` | Per-request nonce callback for inline scripts and styles. |
| `subdomain` | Restrict routing to a [specific hostname](../README.md#subdomains). |

See [password protection](../README.md#protect-check-output) for HTTP Basic
credentials and [environment diagnostics](../README.md#environment-diagnostics)
for the separate Flask `EnvironmentDump` helper.

## Deployment probes

`healthcheck.probes.KubernetesProbes(*, liveness=None, readiness=None, startup=None, observers=())`
registers only the groups you supply. Use `init_app(app, prefix="")` for
Flask or FastAPI and `django_urls()` for Django.
See [Kubernetes probes](operations.md#kubernetes-probes).

## Telemetry

- `healthcheck.telemetry.Prometheus(registry=None)` registers status, duration and failure metrics with a Prometheus registry.
- `healthcheck.telemetry.OpenTelemetry(*, meter_provider=None, tracer_provider=None)` uses the supplied providers or the configured global providers.

Pass instances in `observers`. See [Metrics and traces](operations.md#metrics-and-traces).

## Shared cache

`healthcheck.redis.RedisCache(client, *, prefix)` accepts a synchronous
redis-py client and a required key prefix. Pass the instance as `cache_handler`.
See [Shared Redis cache](operations.md#shared-redis-cache).
