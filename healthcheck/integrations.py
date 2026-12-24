"""Translate framework requests and responses at the HTTP boundary."""

import base64
import hmac
import json
import re
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from urllib.request import parse_http_list
from wsgiref.headers import Headers as ResponseHeaders

from . import _json_response


@dataclass(frozen=True)
class WebContext:
    project: str
    root: Path
    path: str
    dumps: Callable = json.dumps


_web = ContextVar("healthcheck_web", default=None)


def current_web():
    context = _web.get()
    if context is not None:
        return context
    # Older Flask applications call snapshot() directly from scheduled jobs.
    try:
        from flask import current_app, has_app_context
    except ImportError:
        pass
    else:
        if has_app_context():
            return WebContext(
                current_app.name, Path(current_app.root_path), "", current_app.json.dumps
            )
    return WebContext("Healthcheck", Path.cwd(), "")


def _basic_matches(header, password):
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        credentials = base64.b64decode(token.strip(), validate=True)
    except ValueError:
        return False
    return hmac.compare_digest(credentials, b"healthcheck:" + password)


def _prefers_html(header):
    """Compare the two available representations. Equal matches default to JSON."""
    qualities = {}
    for entry in parse_http_list(header):
        media, *params = entry.lower().split(";")
        quality = 1.0
        for param in params:
            key, _, value = param.partition("=")
            if key.strip() != "q" and param.strip():
                # Neither offered representation has media parameters.
                quality = -1
                break
            if key.strip() == "q":
                value = value.strip().strip('"')
                quality = (
                    float(value) if re.fullmatch(r"0(?:[.][0-9]*)?|1(?:[.]0*)?", value) else -1
                )
        if quality >= 0:
            media = media.strip()
            qualities[media] = max(quality, qualities.get(media, 0))

    def rank(media):
        # A more specific range overrides a wildcard, even when its q is zero.
        for specificity, candidate in enumerate((media, media.split("/")[0] + "/*", "*/*")):
            if candidate in qualities:
                return qualities[candidate], -specificity
        return 0, -3

    html = rank("text/html")
    return html[0] > 0 and html > rank("application/json")


@contextmanager
def _request(health, context, request, *, flask=False):
    if flask:
        auth = request.authorization if health.details_protected else None
        authorized = bool(
            auth
            and auth.type == "basic"
            and auth.username == "healthcheck"
            and auth.password
            and hmac.compare_digest(auth.password.encode("utf-8"), health._details_password)
        )
        html = (
            request.accept_mimetypes.best_match(["application/json", "text/html"])
            == "text/html"
        )
    else:
        authorized = health.details_protected and _basic_matches(
            request.headers.get("Authorization", ""), health._details_password
        )
        html = _prefers_html(request.headers.get("Accept", ""))
    token = _web.set(context)
    try:
        with health._authorization(authorized):
            yield html
    finally:
        _web.reset(token)


def _response(health, results, html, *, flask=False):
    passed = all(result["passed"] for result in results)
    if hasattr(health, "probe_response"):
        return health.probe_response(passed)
    status = health.success_status if passed else health.failed_status
    handler = health.success_handler if passed else health.failed_handler
    configured = health.success_headers if passed else health.failed_headers
    configured = configured() if callable(configured) else configured
    if flask:
        from werkzeug.datastructures import Headers

        headers = Headers(configured)
        values = headers.getlist("Vary")
    else:
        items = configured.items() if hasattr(configured, "items") else configured
        headers = ResponseHeaders(list(items))
        values = headers.get_all("Vary")
    vary = [key.strip() for value in values for key in value.split(",")]
    for key in ["Accept"] + (["Authorization"] if health.details_protected else []):
        if key.lower() not in {v.lower() for v in vary}:
            vary.append(key)
    headers["Vary"] = ", ".join(vary)
    if not health.cache_enabled:
        headers["Cache-Control"] = "no-store"
    if health.details_protected:
        headers["Cache-Control"] = "private, no-store"
    if html:
        from .dashboard import render_html

        headers["Content-Type"] = "text/html; charset=utf-8"
        headers["Cache-Control"] = "no-store"
        return render_html(health, results), status, headers
    if handler is _json_response and health.application:
        handler = health.json_response
    if handler == health.json_response:
        headers["Content-Type"] = "application/json"
        headers["Cache-Control"] = "no-store"
    message = handler(results) if handler else ("OK" if passed else "NOT OK")
    return message, status, headers


def _hostname(value):
    """Validate the configured DNS name before accepting requests."""
    host = value.lower().removesuffix(".")
    if len(host) > 253 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in host.split(".")
    ):
        raise ValueError("subdomain must be a DNS hostname without a scheme, port or path")
    return host


def _matches_host(expected, host):
    if expected is None:
        return True
    name, separator, port = host.partition(":")
    if separator and not (port.isascii() and port.isdigit()):
        return False
    return name.lower().removesuffix(".") == expected


def _web_hostname(health):
    if health.subdomain is None:
        return None
    name = _hostname(health.subdomain)
    if "." not in name:
        raise ValueError("Provide a full subdomain such as status.example.com")
    return name


def bind_flask(health, app, path):
    if not health.details_protected:
        health._details_password = health._validate_password(
            app.config.get("HEALTHCHECK_DETAILS_PASSWORD")
        )
    health._logger = lambda: app.logger
    options = dict(health.options)
    if health.subdomain is not None:
        # Flask supports relative names and dynamic rules with subdomain_matching.
        if getattr(app, "subdomain_matching", False):
            server = (app.config.get("SERVER_NAME") or "").split(":")[0].lower()
            name = health.subdomain
            if server and name.lower().endswith("." + server):
                name = name[: -len(server) - 1]
            options["subdomain"] = name
        else:
            _web_hostname(health)
    if path:
        app.add_url_rule(path, view_func=health.check, **options)


def flask_response(health):
    from flask import current_app, has_request_context, request

    if not has_request_context():
        return _response(health, health._results(), False, flask=True)
    if health.subdomain is not None and not current_app.subdomain_matching:
        if not _matches_host(_web_hostname(health), request.host):
            from flask import abort

            abort(404)
    context = WebContext(
        current_app.name,
        Path(current_app.root_path),
        request.script_root + request.path,
        current_app.json.dumps,
    )
    with _request(health, context, request, flask=True) as html:
        return _response(health, health._results(), html, flask=True)


def bind_fastapi(health, app, path):
    from fastapi import Request, Response

    hostname = _web_hostname(health)

    async def endpoint(request: Request):
        if not _matches_host(hostname, request.headers.get("host", "")):
            return Response(status_code=404)
        context = WebContext(app.title, Path.cwd(), request.url.path)
        with _request(health, context, request) as html:
            results = await health._results_async()
            body, status, headers = _response(health, results, html)
        return Response(content=body, status_code=status, headers=dict(headers))

    if path:
        app.add_api_route(path, endpoint, **{"include_in_schema": False, **health.options})


def django_view(health):
    from django.conf import settings
    from django.http import HttpResponse
    from django.views.decorators.http import require_safe

    hostname = _web_hostname(health)

    @require_safe
    def endpoint(request):
        if hostname and not _matches_host(hostname, request.get_host()):
            return HttpResponse(status=404)
        root = Path(getattr(settings, "BASE_DIR", Path.cwd()))
        context = WebContext(root.name, root, request.path)
        with _request(health, context, request) as html:
            body, status, headers = _response(health, health._results(), html)
        return HttpResponse(body, status=status, headers=dict(headers))

    return endpoint
