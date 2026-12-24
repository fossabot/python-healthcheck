<h1 align="center">python-healthcheck</h1>

<p align="center"><strong>Python health checks for scripts, Flask, FastAPI and Django.</strong></p>

<p align="center">
  <a href="https://pypi.org/project/python-healthcheck/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/python-healthcheck"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB">
  <img alt="Async support" src="https://img.shields.io/badge/async-supported-00796B">
  <a href="https://app.codecov.io/gh/wangsha/python-healthcheck"><img alt="Codecov coverage" src="https://codecov.io/gh/wangsha/python-healthcheck/branch/main/graph/badge.svg"></a>
  <a href="LICENSE.txt"><img alt="License MIT" src="https://img.shields.io/badge/license-MIT-brightgreen.svg"></a>
<a href="https://app.fossa.com/projects/git%2Bgithub.com%2Fwangsha%2Fpython-healthcheck?ref=badge_shield" alt="FOSSA Status"><img src="https://app.fossa.com/api/projects/git%2Bgithub.com%2Fwangsha%2Fpython-healthcheck.svg?type=shield"/></a>
</p>

<p align="center">
  <a href="#try-the-demo">Try the demo</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#web-integrations">Web integrations</a> ·
  <a href="#dashboard">Dashboard</a> ·
  <a href="#json-api">JSON API</a> ·
  <a href="#protect-check-output">Protect check output</a> ·
  <a href="#subdomains">Subdomains</a> ·
  <a href="#operations">Operations</a> ·
  <a href="docs/index.md">Documentation</a> ·
  <a href="#caching">Caching</a> ·
  <a href="#scheduled-checks">Scheduled checks</a> ·
  <a href="#development">Development</a>
</p>

Register each dependency as a Python function. Run checks in a script or
scheduled job, or expose them over HTTP. The same endpoint serves JSON to
monitors and a dashboard to browsers.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wangsha/python-healthcheck/main/docs/images/dashboard-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/wangsha/python-healthcheck/main/docs/images/dashboard-light.png">
  <img src="https://raw.githubusercontent.com/wangsha/python-healthcheck/main/docs/images/dashboard-light.png" alt="Service health dashboard showing a payment gateway timeout and passing PostgreSQL and Redis checks." width="100%">
</picture>


[![FOSSA Status](https://app.fossa.com/api/projects/git%2Bgithub.com%2Fwangsha%2Fpython-healthcheck.svg?type=large)](https://app.fossa.com/projects/git%2Bgithub.com%2Fwangsha%2Fpython-healthcheck?ref=badge_large)

## Try the demo

Run the dashboard with [uv](https://docs.astral.sh/uv/)
from any directory, without cloning the repository.

```sh
uvx python-healthcheck demo
```

From a checkout, run `uv run demo.py` in the project root.

Open [the dashboard](http://127.0.0.1:8080/healthcheck) and enter `demo123`
to reveal the simulated payment gateway timeout. HTTP 500 is intentional.
Compare it with [the healthy dashboard](http://127.0.0.1:8080/healthy),
which returns HTTP 200 with all three checks passing.

[The demo](healthcheck/cli.py) simulates every dependency.
No database, Redis server or external API is needed. Append `--port 9000`
to either command if port 8080 is busy. Press Ctrl+C to stop.

### How uvx works

[`uvx`](https://docs.astral.sh/uv/concepts/tools/) is shorthand for `uv tool run`.
It runs the CLI in an isolated environment and caches packages for faster
repeat runs. If Flask is missing, the demo loads the same release with the
Flask extra. Your project's dependencies stay unchanged.

| To run | Command |
| --- | --- |
| Latest published release | `uvx python-healthcheck@latest demo` |
| A specific release | `uvx python-healthcheck@1.4.0 demo` |
| Demo on another port | `uvx python-healthcheck demo --port 9000` |
| CLI help | `uvx python-healthcheck --help` |

With pip, run `python -m pip install "python-healthcheck[flask]"` in a virtual environment
and run `python-healthcheck demo`.

## Quick start

### 1. Choose your installation

Install [python-healthcheck from PyPI](https://pypi.org/project/python-healthcheck/)
in a virtual environment with Python 3.10 or newer. Choose the command for your use case.

| Use case | Installation |
| --- | --- |
| Standalone scripts and workers | `python -m pip install python-healthcheck` |
| Flask | `python -m pip install "python-healthcheck[flask]"` |
| FastAPI | `python -m pip install "python-healthcheck[fastapi]"` |
| Django | `python -m pip install "python-healthcheck[django]"` |
| Prometheus metrics | `python -m pip install "python-healthcheck[prometheus]"` |
| OpenTelemetry metrics and traces | `python -m pip install "python-healthcheck[opentelemetry]"` |
| Redis shared cache | `python -m pip install "python-healthcheck[redis]"` |
| All runtime integrations | `python -m pip install "python-healthcheck[all]"` |

The standalone runner uses the Python standard library, plus `tomli` on
Python 3.10 for version discovery. Each web extra adds the dashboard and
HTTP helpers. Only the Flask extra requires Werkzeug. Install an ASGI server separately if your FastAPI project
doesn't already include one.

**Migrating from `healthcheck`?** Select the Flask extra for an existing Flask app.
Keep your `from healthcheck import HealthCheck` imports and route registration.
Replace the old distribution in a clean environment because both packages
install the same module.

### 2. Write a check

Save this as `checks.py`. Each check returns a boolean and a JSON-serializable
value. Use unique function names because each name also serves as a cache key.

```python
from shutil import disk_usage


def disk_space_check():
    disk = disk_usage(".")
    free_pct = 100 * disk.free / disk.total
    return free_pct >= 10, {"free_percent": round(free_pct, 1)}
```

### 3. Run it anywhere

Save this as `monitor.py` and run `python monitor.py`. The exit code is 1 if
any check fails. No web server or application context is required.

```python
import json

from checks import disk_space_check
from healthcheck import CheckRunner

runner = CheckRunner(checkers=[disk_space_check])
report = runner.run()
print(json.dumps(report, indent=2))
raise SystemExit(1 if report["failed_checks"] else 0)
```

Use `await runner.run_async()` for a mix of synchronous and asynchronous
checks. Checks run in registration order. The asynchronous runner awaits
coroutines and runs synchronous checks in worker threads.

## Web integrations

All three examples reuse `checks.py`. Each exposes `/healthcheck` with the
same [dashboard](#dashboard), [JSON format](#json-api) and [optional password](#protect-check-output).

### Flask

Save as `example.py` and run `python -m flask --app example run`.

```python
from flask import Flask

from checks import disk_space_check
from healthcheck import HealthCheck

app = Flask(__name__)
health = HealthCheck(app, "/healthcheck")
health.add_check(disk_space_check)
```

Using an application factory? Create `HealthCheck()` first and call
`health.init_app(app, "/healthcheck")` inside the factory.

### FastAPI

Save as `api.py` and run `uvicorn api:app` with Uvicorn installed. The route
automatically uses the async runner. This example also checks whether the
event loop can resume a coroutine within half a second.

```python
import asyncio

from fastapi import FastAPI

from checks import disk_space_check
from healthcheck import HealthCheck

app = FastAPI(title="Orders")
health = HealthCheck(app, "/healthcheck")


async def event_loop_check():
    loop = asyncio.get_running_loop()
    start = loop.time()
    await asyncio.sleep(0)
    delay = loop.time() - start
    return delay < 0.5, {"delay_ms": round(delay * 1000, 2)}


health.add_check(disk_space_check)
health.add_check(event_loop_check)
```

### Django

Add a synchronous view to your project's `urls.py`. Keep the existing routes.

```python
from django.urls import path

from checks import disk_space_check
from healthcheck import HealthCheck

health = HealthCheck(checkers=[disk_space_check])
urlpatterns = [
    path("healthcheck", health.as_django_view(), name="healthcheck"),
]
```

Use synchronous checks for Flask and Django. The Django view accepts
GET and HEAD. No middleware or `INSTALLED_APPS` entry is required.

### Subdomains

To serve checks only on `status.example.com`, pass the full hostname without
a scheme, port or path. For Flask and FastAPI, replace the route registration
with this example.

```python
health = HealthCheck(app, "/healthcheck", subdomain="status.example.com")
health.add_check(disk_space_check)
```

For Django, set the same option on `HealthCheck(subdomain="status.example.com")`
before calling `as_django_view()`. Include the hostname in `ALLOWED_HOSTS`.
Flask apps with `subdomain_matching=True` and `SERVER_NAME="example.com"`
can also use the relative name `subdomain="status"`.

Other hosts receive a 404 before any check runs. Django may reject a host
outside `ALLOWED_HOSTS` with a 400 first. Omitting `subdomain` leaves host
routing to your framework. Configure DNS and your reverse proxy to forward
the intended host. Use separate access controls for sensitive data.

### Inspect the endpoint

Open `/healthcheck` in a browser or request JSON. The Flask development
server defaults to port 5000. Django and Uvicorn normally use 8000.

```sh
curl -i -H 'Accept: application/json' http://127.0.0.1:5000/healthcheck
```

To simulate a failure, change the threshold from `10` to `101` and restart
the server. The disk check moves to the top and the endpoint returns HTTP 500.

## Dashboard

| When you want to… | Use |
| --- | --- |
| Find a failing dependency | Failed checks appear first. Filter by **Failed**, **Passed**, or **All**. |
| Investigate a slow check | Compare durations and expand a row to inspect its output. |
| Identify a deployment | Show the version, host, stage, region and custom [application metadata](#application-metadata). |
| Compare with a monitor | Expand **Raw JSON** to inspect the dashboard snapshot. |

The dashboard ships with the package and uses no external assets. It follows
the browser's theme and time zone by default. Switch to light or dark mode,
or select UTC to compare timestamps with logs. Times use a 12-hour clock.
Without JavaScript or time zone detection, timestamps stay in UTC.

<details>
<summary>Browser preferences and Content Security Policy</summary>

The dashboard saves preferences in local storage for the current origin.
It uses `healthcheck.theme`, `healthcheck.timezone`, `healthcheck.filter` and
`healthcheck.section.*`. A check's expanded state resets when its outcome
changes. If storage is unavailable, controls still work until reload.

The dashboard never saves check output or passwords in local storage.
For a strict Content Security Policy, pass a per-request nonce callback as
`nonce=` to `HealthCheck` for the inline styles and script.

</details>

## JSON API

Browsers that prefer `text/html` get the dashboard automatically. JSON requests,
`*/*` and requests without an `Accept` header use the JSON handler by default.
Custom status codes apply to both formats.

| Default HTTP status | Meaning |
| --- | --- |
| `200` | All checks passed. |
| `500` | At least one check failed or raised an exception. |

For example, a disk with 7.2% free space produces a response like this.

```json
{
  "status": "failure",
  "timestamp": "2026-12-24T07:30:00Z",
  "summary": {
    "total": 1,
    "passed": 0,
    "failed": 1,
    "total_duration_ms": 0.42
  },
  "failed_checks": ["disk_space_check"],
  "results": [
    {
      "checker": "disk_space_check",
      "output": {"free_percent": 7.2},
      "passed": false,
      "duration_ms": 0.42,
      "checked_at": "2026-12-24T07:30:00Z",
      "expires_in_seconds": 9
    }
  ],
  "hostname": "orders-01"
}
```

`timestamp` records when the response was assembled. `checked_at` records when
that check ran. Both use UTC. `total_duration_ms` sums the individual check
durations, including cached results, so it can exceed the HTTP request time.

## Protect check output

**Check output is public by default.** To hide it in HTML and JSON, replace
the Flask or FastAPI initialization below. For Django, pass the same
`details_password` argument when constructing `HealthCheck()`.

```python
import os

health = HealthCheck(
    app, "/healthcheck", details_password=os.environ["HEALTHCHECK_DETAILS_PASSWORD"]
)
```

In Flask, you can also set `app.config["HEALTHCHECK_DETAILS_PASSWORD"]` before
initialization. Blank and non-string passwords are rejected.

| Request | Check output |
| --- | --- |
| Missing or incorrect password | `Password required` |
| Correct password | Fresh results for this request only, bypassing the shared cache |

Check names, status, timings and application metadata stay visible. Monitors
still receive the usual health status code. Restrict access to the entire
endpoint if those fields are sensitive.

Use **Unlock details** over HTTPS or on localhost. API clients use HTTP Basic
with the username `healthcheck`. This command prompts for the password.

```sh
curl -u healthcheck http://127.0.0.1:5000/healthcheck
```

Use HTTPS outside localhost, rate-limit requests and exclude authorization
headers from logs. Checks that handle their own redaction can inspect
`health.details_authorized` during execution.

## Application metadata

Pass an `application` callback to identify the deployment. This example
replaces the Flask or FastAPI initialization. Django accepts the same callback.

```python
def application_metadata():
    return {"PROJECT": "orders", "STAGE": "staging", "build_id": 42}


health = HealthCheck(app, "/healthcheck", application=application_metadata)
```

The dashboard header recognizes `PROJECT`, `VERSION`, `hostname`, `STAGE` and
`AWS_REGION`. Other fields appear under **Application**, including nested JSON.
The default JSON handler includes the callback data under `application`.
Only supply values safe for public display.

### Version discovery

An explicit nonempty `VERSION` from the application callback wins. Otherwise the
dashboard searches the Flask app directory, Django’s `BASE_DIR`, or the
FastAPI process working directory. For a Python package, its parent is tried
first. Discovery is cached per root and source. Set `HealthCheck(app, "/healthcheck", version_source=path)` to limit
discovery to a project directory or a single file. Missing versions are omitted.

Use `from healthcheck import discover_version` and `discover_version(path)` for
startup metadata outside the dashboard. The search order is `pyproject.toml`
(project, then Poetry), `setup.cfg` (metadata), `package.json`, `VERSION`,
`VERSION.txt`, `version.txt`, `setup.py`, `_version.py`, `version.py`, and
`__init__.py`. Python files are parsed for literal `setup(version=...)`,
`__version__`, or `VERSION` values without executing code. Missing, malformed,
and dynamic versions are skipped. The helper returns `None` if nothing matches.

## Operations

### Prometheus and OpenTelemetry

Install `.[prometheus]`, `.[opentelemetry]` or both. Pass observers to
`CheckRunner`, `HealthCheck` or `KubernetesProbes`. The library records actual
executions and skips cache hits. It does not send check output or passwords
to these observers.

```python
from prometheus_client import CollectorRegistry, generate_latest

from checks import disk_space_check
from healthcheck import CheckRunner
from healthcheck.telemetry import OpenTelemetry, Prometheus

registry = CollectorRegistry()
runner = CheckRunner(
    checkers=[disk_space_check],
    observers=[Prometheus(registry), OpenTelemetry()],
)
runner.run()
print(generate_latest(registry).decode())
```

Expose the registry through your internal metrics endpoint. Prometheus records
`healthcheck_up`, `healthcheck_duration_seconds` and `healthcheck_failures_total`.
OpenTelemetry emits timed spans and metrics through your configured providers.
Configure the SDK and exporters in your application.

### Kubernetes probes

Use separate checks for process health, traffic readiness and startup.
The existing web extra is sufficient. No Kubernetes client is required.

```python
from healthcheck.probes import KubernetesProbes

probes = KubernetesProbes(
    liveness=[],
    readiness=[database_check],
    startup=[initialization_check],
)
probes.init_app(app)  # Flask or FastAPI
```

Replace the two example functions with your checks. In Django, append
`probes.django_urls()` to `urlpatterns` instead of calling `init_app`.

| Route | Purpose |
| --- | --- |
| `/livez` | Verify that the process responds. Keep external services out of liveness. |
| `/readyz` | Decide whether the instance should receive traffic. |
| `/startupz` | Wait for initialization to finish. |

Only configured groups register routes. Each request runs fresh checks and
returns `200 ok` or `503 failed` without diagnostic output.
[See an example Kubernetes manifest](docs/operations.md#kubernetes-probes).

### Redis cache

Use `.[redis]` to share results across workers. Supply a synchronous redis-py
client even with FastAPI. Async checks use worker threads for Redis access.

```python
import os

from redis import Redis

from checks import disk_space_check
from healthcheck import CheckRunner
from healthcheck.redis import RedisCache

client = Redis.from_url(os.environ["REDIS_URL"], socket_connect_timeout=0.5, socket_timeout=0.5)
runner = CheckRunner(
    checkers=[disk_space_check],
    cache_handler=RedisCache(client, prefix="orders:production:public:v1"),
)
```

Use a distinct prefix for each deployment and access policy. Redis honors
each check's TTL. A Redis outage falls back to executing checks locally.
Protected entries are redacted. Unlocked requests bypass Redis.

## Caching

The default in-memory cache keeps passing results for 27 seconds and failures
for 9 seconds. Set `success_ttl` and `failed_ttl` in seconds to adjust them.
For an external cache, pass a `cache_handler` callable that returns a mapping
of check names to saved results.

To run every check on every request, pass `cache=False` to `HealthCheck` or
`CheckRunner`. This skips the in-memory cache and the external provider,
reports zero seconds to expiry and sends `Cache-Control: no-store` on HTTP
responses. It applies to both synchronous and asynchronous checks.

```python
health = HealthCheck(app, "/healthcheck", cache=False)
health.add_check(disk_space_check)
```

For a single uncached run, use `run_fresh()` or `run_fresh_async()`.

## Scheduled checks

Use the standalone runner or a web `HealthCheck` instance in your own job.
Checks that call Flask’s `current_app` still need a Flask app context.

```python
from healthcheck import format_results

results = runner.run_fresh(success_ttl=960)
snapshot = format_results(results.values())
```

For async checks, use `await runner.run_fresh_async(success_ttl=960)`.
Like its async counterpart, `run_fresh()` bypasses the cache and HTTP handlers. Your application controls
scheduling, storage and alerting. With password protection enabled, scheduled
results are redacted by default.

**Trusted jobs only.** Use `runner.run_fresh(include_details=True)` to collect
private diagnostics. Send only the failed items to your alerting system.
Redact every output on a separate copy before writing to a public cache.

## Environment diagnostics

The Flask helper `EnvironmentDump` is optional and independent of the health route. Its default
sections include process environment, configuration, operating system, and
installed packages. Protect this endpoint. Key-based masking cannot guarantee
that all sensitive values are removed. To expose only a custom section, disable
the built-in sections.

```python
from healthcheck import EnvironmentDump

diagnostics = EnvironmentDump(
    app,
    "/environment",
    include_os=False,
    include_python=False,
    include_process=False,
    include_config=False,
)
diagnostics.add_section("application", lambda: {"name": app.name})
```

## Development

Use uv 0.14.x. Dependency groups are for contributors and are separate from
the runtime extras installed by library users.

| Group | Includes |
| --- | --- |
| `dev` (default) | Tests and linting |
| `test` | pytest, coverage, HTTP clients and test backends |
| `lint` | Ruff alone |
| `tooling` | pre-commit and Ruff |

For a complete contributor setup, include the optional hooks and all runtime extras.

```sh
uv sync --locked --extra all --group tooling
uv run --no-sync pre-commit install
uv run --no-sync pre-commit run --all-files
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
uv build
```

To inspect uncovered lines and generate the same report used by Codecov, run
`uv run --no-sync python -m pytest --cov --cov-report=term-missing --cov-report=xml:coverage.xml`.
The coverage job uploads only `coverage.xml` to Codecov. It authenticates
with GitHub Actions OIDC, so no Codecov secret is needed.

CI exercises the installed package on Python 3.10 through 3.15. To reproduce
that check locally, run `uv sync --locked --no-dev --group test --extra all --no-editable` followed by
`uv run --no-sync python -I -m pytest --import-mode=importlib`. Both the
source archive and wheel are written to `dist/`. The dashboard template
ships inside the package.

### Documentation and releases

Read the [getting started guide](docs/index.md) and [API reference](docs/api.md)
directly in the repository. For version-specific guidance, open these files
at the corresponding Git tag.

CI enforces **100% Python statement coverage**. When configured, SonarQube Cloud
analyzes maintainability and imports the same coverage report as Codecov.
Dependabot checks uv and
GitHub Actions weekly. CodeQL analyzes Python and workflows. OpenSSF
Scorecard reports repository security findings. Release Please prepares
release PRs from Conventional Commits. After merge, the release workflow
tests the tagged revision and publishes via PyPI Trusted Publishing.

See the [maintainer guide](docs/maintainers.md) for service setup and the
[operations guide](docs/operations.md) for metrics, cache and probe examples.

## Credits

<a name="maintenance-wangsha"></a>

Frank Stratton created the original Healthcheck library at Runscope.
[Sha (@wangsha)](https://github.com/wangsha) maintains this independent
continuation. Thank you to Frank and everyone who contributed to the original project.

## Contributors

<!-- ALL-CONTRIBUTORS-LIST:START -->
<!-- prettier-ignore-start -->
<!-- markdownlint-disable -->
<table>
  <tbody>
    <tr>
      <td align="center" valign="top" width="16.66%"><a href="https://github.com/frankstratton"><img src="https://avatars.githubusercontent.com/u/293509?v=4&size=72" width="72px" height="72px" alt="Frank Stratton"/><br /><sub><b>Frank Stratton</b></sub></a><br /><a href="https://github.com/wangsha/python-healthcheck/commits?author=frankstratton" title="Code">💻</a>&nbsp;<a href="https://github.com/wangsha/python-healthcheck/commits?author=frankstratton" title="Documentation">📖</a></td>
      <td align="center" valign="top" width="16.66%"><a href="https://github.com/wangsha"><img src="https://avatars.githubusercontent.com/u/221029?v=4&size=72" width="72px" height="72px" alt="Sha"/><br /><sub><b>Sha</b></sub></a><br /><a href="#maintenance-wangsha" title="Maintenance">🚧</a>&nbsp;<a href="https://github.com/wangsha/python-healthcheck/commits?author=wangsha" title="Code">💻</a>&nbsp;<a href="https://github.com/wangsha/python-healthcheck/commits?author=wangsha" title="Documentation">📖</a>&nbsp;<a href="https://github.com/wangsha/python-healthcheck/commits?author=wangsha" title="Tests">⚠️</a></td>
    </tr>
  </tbody>
</table>

<!-- markdownlint-restore -->
<!-- prettier-ignore-end -->

<!-- ALL-CONTRIBUTORS-LIST:END -->

We recognize code, testing, documentation and project maintenance through
[All Contributors](https://allcontributors.org/). See the [maintainer guide](docs/maintainers.md)
to add a contributor.

## License

Released under the [MIT license](LICENSE.txt).

Copyright © 2026–present Sha and python-healthcheck contributors.