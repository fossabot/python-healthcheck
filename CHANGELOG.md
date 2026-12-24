# Healthcheck Changelog

## [1.4.2](https://github.com/wangsha/python-healthcheck/compare/v1.4.1...v1.4.2) (2026-12-24)


### Bug Fixes

* load dashboard screenshots on PyPI using absolute URLs ([6c73d13](https://github.com/wangsha/python-healthcheck/commit/6c73d13e1e5ba58917ab4dd88ef1cb9886f1bfe5))

## [1.4.1](https://github.com/wangsha/python-healthcheck/compare/v1.4.0...v1.4.1) (2026-12-24)


### Documentation

* show PyPI installation and demo commands ([11dbe64](https://github.com/wangsha/python-healthcheck/commit/11dbe646174dc58b0e98d3e113acb0dff3b6171b))

### 1.4.0

- Launch the local dashboard with `uvx python-healthcheck demo` or `uv run demo.py`.
- Keep Werkzeug in the Flask extra only and separate test, lint and hook dependencies.
- Add optional Redis, Prometheus and OpenTelemetry integrations and Kubernetes probes.
- Add Markdown documentation, dependency updates, security scans and automated releases.

- Allow disabling result caching and restricting the dashboard and API to a subdomain.
- Run checks without a web framework using `CheckRunner`.
- Install Flask, FastAPI and Django integrations as optional extras.
- Support mixed sync and async checks in FastAPI and the standalone async runner.
- Publish as `python-healthcheck` while keeping the `healthcheck` import.
- Add the HTML dashboard, application metadata, version discovery and check timings.
- Support optional password protection and trusted server-side diagnostics.

- Build the library and bundled dashboard with uv and PEP 621 metadata.
- Test installed packages on Python 3.10 through 3.15.
- Restore environment diagnostics without pip and mask secret and credential keys.
- Keep each request's external cache local while checks are running.

### 1.3.1
- Fix for 'Inappropriate ioctl for device' error on posix systems.

### 1.3.0
- Adds support for init_app construction of healthcheck objects. Thanks to
  Iuri de Silvio for the pull request.


### 1.2.0
- Adds support for Python 3.x. Thanks to Guilherme D'Amoreira for the pull
request.

### 1.1.0
- Added the `EnvironmentDump` class which provides a second endpoint for
details about your application's environment.

### 1.0.0
- Incremented the version number to indicate that this is a stable release.

### 0.2
- Added caching to health check responses. Successful checks are cached for 27
seconds; failures are cached for 9 seconds.
- Removed the "simple" view of the health check, which had been available with
the query string `?simple=true`. This isn't necessary now that we cache the
results of the checks.
- Added `timestamp` field to the outer level of the JSON response, and
`timestamp` and `expires` to each check result.
