# python-healthcheck

Run the same dependency checks in a worker, in a deployment probe, or behind
a Flask, FastAPI or Django endpoint. Each check returns a boolean and a
JSON-serializable result. Use a unique function name for each dependency.

- [README](../README.md) — installation, framework examples and dashboard
- [API reference](api.md) — runner methods, configuration and return values
- [Operations guide](operations.md) — metrics, Redis and Kubernetes
- [Maintainer guide](maintainers.md) — testing, repository setup and publishing

[Try the demo](../README.md#try-the-demo) with `uv run demo.py` from a checkout
or `uvx python-healthcheck demo` once the package is on PyPI.

## First check

From a local checkout, install with `python -m pip install .`. Select a web
extra such as `python -m pip install ".[flask]"` to serve the dashboard.

```python
from shutil import disk_usage

from healthcheck import CheckRunner


def disk_space():
    free = disk_usage(".").free
    return free > 100_000_000, {"free_bytes": free}


runner = CheckRunner(checkers=[disk_space])
print(runner.run())
```

Use `await runner.run_async()` for mixed synchronous and asynchronous checks.
To serve the same check with Flask or FastAPI, use
`HealthCheck(app, "/healthcheck", checkers=[disk_space])`. For Django, pass
`HealthCheck(checkers=[disk_space]).as_django_view()` to `path()`.

![Dashboard with a simulated timeout](images/dashboard-light.png)

## Protect diagnostics

The default endpoint exposes output. Set `details_password` to a nonempty
secret to redact output in HTML and JSON. Names, timings and metadata remain
public. Use TLS and keep secrets out of metadata. An authorized request runs
fresh checks and bypasses shared caching. Trusted scheduled jobs can use
`run_fresh(include_details=True)` and must keep that result private.
