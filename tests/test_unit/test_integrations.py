import asyncio
import base64
import threading

import pytest

from healthcheck import HealthCheck


def protected_health():
    return HealthCheck(
        failed_status=503,
        details_password="fixture",
        application=lambda: {"PROJECT": "Orders", "build": 42},
        failed_headers={"Content-Type": "application/json", "Vary": "Origin"},
        log_on_failure=False,
    )


def headers(html=False, password=None):
    values = {"Accept": "text/html" if html else "*/*"}
    if password:
        token = base64.b64encode(f"healthcheck:{password}".encode()).decode()
        values["Authorization"] = "Basic " + token
    return values


def verify(status, response_headers, body, html, password):
    assert status == 503
    assert ("private diagnostic" in body) == (password == "fixture")
    assert "no-store" in response_headers["Cache-Control"]
    assert {"Origin", "Accept", "Authorization"} <= set(response_headers["Vary"].split(", "))
    assert "Orders" in body
    if html:
        assert "text/html" in response_headers["Content-Type"]
        assert "Service health" in body
        assert "<script>unsafe" not in body
    else:
        import json

        result = json.loads(body)
        assert result["application"]["build"] == 42
        assert result["failed_checks"] == ["db"]
        assert result["results"][0]["checker"] == "db"


def test_fastapi_mixed_checks():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    app = FastAPI()
    health = protected_health()
    health.init_app(app, "/healthcheck")
    calls = []
    main_thread = threading.get_ident()

    def ping():
        assert threading.get_ident() != main_thread
        return True, "ok"

    async def db():
        await asyncio.sleep(0)
        calls.append(health.details_authorized)
        return False, "private diagnostic <script>unsafe</script>"

    health.add_check(ping)
    health.add_check(db)

    async def exercise():
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            for html in (True, False):
                for password in (None, "wrong", "fixture", None):
                    response = await client.get("/healthcheck", headers=headers(html, password))
                    verify(
                        response.status_code, response.headers, response.text, html, password
                    )
            assert (await client.post("/healthcheck")).status_code == 405

    asyncio.run(exercise())
    assert calls == [False, True, True]


def test_django_url_and_cache():
    import django
    from django.conf import settings

    if not settings.configured:
        settings.configure(SECRET_KEY="test-only", ALLOWED_HOSTS=["testserver"])
        django.setup()
    from types import ModuleType

    from django.test import Client, override_settings
    from django.urls import path

    health = protected_health()
    calls = []

    def db():
        calls.append(health.details_authorized)
        return False, "private diagnostic <script>unsafe</script>"

    health.add_check(db)
    urls = ModuleType("test_urls")
    urls.urlpatterns = [path("healthcheck", health.as_django_view())]
    with override_settings(ROOT_URLCONF=urls):
        client = Client()
        for html in (False, True):
            for password in (None, "wrong", "fixture", None):
                response = client.get("/healthcheck", headers=headers(html, password))
                verify(
                    response.status_code,
                    response.headers,
                    response.content.decode(),
                    html,
                    password,
                )
        assert client.post("/healthcheck").status_code == 405
    assert calls == [False, True, True]


@pytest.mark.parametrize("framework", ["fastapi", "django"])
def test_default_success(framework):
    if framework == "fastapi":
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        app = FastAPI()
        HealthCheck(app, "/h")

        async def request():
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                return await client.get("/h")

        response = asyncio.run(request())
    else:
        from django.conf import settings

        if not settings.configured:
            settings.configure(SECRET_KEY="test-only", ALLOWED_HOSTS=["testserver"])
            import django

            django.setup()
        from django.test import RequestFactory

        response = HealthCheck().as_django_view()(RequestFactory().get("/h"))
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/json"


@pytest.mark.parametrize("framework", ["flask", "fastapi", "django"])
def test_subdomain_before_checks(framework):
    calls = []

    def ping():
        calls.append(1)
        return True, len(calls)

    health = HealthCheck(subdomain="status.example.com", cache=False, checkers=[ping])
    hosts = [
        "example.com",
        "status.example.com.evil.test",
        "STATUS.example.com:8000",
        "status.example.com",
    ]
    if framework == "flask":
        from flask import Flask

        app = Flask(__name__)
        health.init_app(app, "/h")
        client = app.test_client()
        responses = [client.get("/h", headers={"Host": host}) for host in hosts]
    elif framework == "fastapi":
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        app = FastAPI()
        health.init_app(app, "/h")

        async def exercise():
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                return [await client.get("/h", headers={"Host": host}) for host in hosts]

        responses = asyncio.run(exercise())
    else:
        import django
        from django.conf import settings
        from django.test import RequestFactory, override_settings

        if not settings.configured:
            settings.configure(SECRET_KEY="test-only")
            django.setup()
        view = health.as_django_view()
        with override_settings(ALLOWED_HOSTS=[".example.com", "status.example.com.evil.test"]):
            responses = [view(RequestFactory().get("/h", HTTP_HOST=host)) for host in hosts]
    assert [r.status_code for r in responses] == [404, 404, 200, 200]
    assert all("no-store" in r.headers["Cache-Control"] for r in responses[2:])
    assert len(calls) == 2
    assert not health.cache


@pytest.mark.parametrize("name", ["status", "status.example.com"])
def test_native_flask_subdomain(name):
    from flask import Flask

    app = Flask(__name__, subdomain_matching=True)
    app.config["SERVER_NAME"] = "example.com"
    HealthCheck(app, "/health", subdomain=name)
    client = app.test_client()
    assert client.get("/health", base_url="https://status.example.com").status_code == 200
    assert client.get("/health", base_url="https://example.com").status_code == 404


@pytest.mark.parametrize(
    ("accept", "html"),
    [
        ("", False),
        ("*/*", False),
        ("text/html, */*;q=0.8", True),
        ("application/json;q=0.9, text/html;q=0.8", False),
        ("text/html;q=0.5, application/json;q=0.5", False),
        ("text/*;q=0.9, application/json;q=0.8", True),
        ("text/html;q=0, */*", False),
        ("text/html;q=bad", False),
        ("text/html;level=1", False),
        ("application/*, text/html", True),
    ],
)
def test_negotiation_matches_flask(accept, html):
    from flask import Flask

    from healthcheck.integrations import _prefers_html

    app = Flask(__name__)
    HealthCheck(app, "/h")
    response = app.test_client().get("/h", headers={"Accept": accept})
    assert (response.mimetype == "text/html") is html
    assert _prefers_html(accept) is html


def test_fastapi_authentication_and_vary_headers():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    app = FastAPI()
    HealthCheck(
        app,
        "/h",
        details_password="café:42",
        checkers=[lambda: (True, "private diagnostic")],
        success_headers=lambda: [
            ("Content-Type", "application/json"),
            ("vary", "Origin"),
            ("Vary", "Accept"),
        ],
    )

    async def exercise():
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            for authorization in (
                "Bearer token",
                "Basic !!!",
                "Basic YmFk",
                "Basic " + base64.b64encode("wrong:café:42".encode()).decode(),
            ):
                response = await client.get("/h", headers={"Authorization": authorization})
                assert "private diagnostic" not in response.text
            response = await client.get("/h", headers=headers(password="café:42"))
            assert response.json()["results"][0]["output"] == "private diagnostic"
            assert response.headers["vary"] == "Origin, Accept, Authorization"
            assert "private diagnostic" not in (await client.get("/h")).text

    asyncio.run(exercise())
