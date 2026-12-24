"""Standalone health checks with optional web integrations."""

import json
import socket

from .core import CheckRunner as CheckRunner
from .core import basic_exception_handler as basic_exception_handler
from .core import check_reduce as check_reduce
from .core import format_results as format_results
from .environment import EnvironmentDump as EnvironmentDump
from .version import discover_version as discover_version


def _json_response(results):
    data = format_results(results)
    data["hostname"] = socket.gethostname()
    return json.dumps(data)


json_success_handler = json_failed_handler = _json_response


class HealthCheck(CheckRunner):
    def __init__(
        self,
        app=None,
        path=None,
        success_status=200,
        success_headers=None,
        success_handler=json_success_handler,
        success_ttl=27,
        failed_status=500,
        failed_headers=None,
        failed_handler=json_failed_handler,
        failed_ttl=9,
        exception_handler=basic_exception_handler,
        checkers=None,
        log_on_failure=True,
        cache_handler=None,
        application=None,
        nonce=None,
        version_source=None,
        details_password: str | None = None,
        cache: bool = True,
        subdomain: str | None = None,
        observers=(),
        **options,
    ):
        super().__init__(
            checkers=checkers,
            success_ttl=success_ttl,
            failed_ttl=failed_ttl,
            cache_handler=cache_handler,
            cache=cache,
            observers=observers,
            log_on_failure=log_on_failure,
            exception_handler=exception_handler,
            details_password=details_password,
        )
        self.application = application
        self.nonce = nonce
        self.version_source = version_source

        self.success_status = success_status
        self.success_headers = success_headers or {"Content-Type": "application/json"}
        self.success_handler = success_handler

        self.failed_status = failed_status
        self.failed_headers = failed_headers or {"Content-Type": "application/json"}
        self.failed_handler = failed_handler

        self.subdomain = subdomain
        self.options = options

        if app:
            self.init_app(app, path)

    def init_app(self, app, path):
        if hasattr(app, "add_url_rule"):
            from .integrations import bind_flask

            bind_flask(self, app, path)
        elif hasattr(app, "add_api_route"):
            from .integrations import bind_fastapi

            bind_fastapi(self, app, path)
        else:
            raise TypeError("Expected Flask or FastAPI. For Django use as_django_view().")

    def as_django_view(self):
        from .integrations import django_view

        return django_view(self)

    def json_response(self, results):
        from .dashboard import snapshot
        from .integrations import current_web

        return current_web().dumps(snapshot(self, results), sort_keys=False)

    def check(self, *args, **kwargs):
        """Legacy Flask view, including direct use with add_url_rule."""
        from .integrations import flask_response

        return flask_response(self)
