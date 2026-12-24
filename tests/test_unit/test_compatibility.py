import asyncio
import importlib
import sys
from types import SimpleNamespace

import pytest
from flask import Flask

from healthcheck import (
    CheckRunner,
    EnvironmentDump,
    HealthCheck,
    check_reduce,
    environment,
    version,
)
from healthcheck.dashboard import snapshot, wants_html
from healthcheck.integrations import _matches_host


def test_legacy_flask_snapshot_and_host_validation(tmp_path, monkeypatch):
    app = Flask("orders")
    file = tmp_path / "VERSION"
    file.write_text("2.1.0")
    health = HealthCheck(version_source=file)
    with app.app_context():
        assert snapshot(health, [])["application"] == {"PROJECT": "orders", "VERSION": "2.1.0"}
        assert health.check()[1] == 200
    with app.test_request_context("/", headers={"Accept": "text/html"}):
        assert wants_html()
    assert not wants_html()
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "flask", None)
        assert snapshot(health, [])["application"]["PROJECT"] == "Healthcheck"
    with pytest.raises(TypeError):
        HealthCheck(object(), "/h")
    for domain in ("status", "https://example.com"):
        with pytest.raises(ValueError):
            HealthCheck(app, "/h", subdomain=domain)
    assert not _matches_host("status.example.com", "status.example.com:bad")


def test_fallback_toml_reader(monkeypatch, tmp_path):
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "3.1.2"')
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "tomllib", None)
        importlib.reload(version)
        assert version.discover_version(tmp_path) == "3.1.2"
    importlib.reload(version)


def test_diagnostic_sections_and_windows_login(monkeypatch):
    dump = EnvironmentDump()
    with pytest.raises(Exception, match="already taken"):
        dump.add_section("python", lambda: {})
    windows = SimpleNamespace(
        name="nt", environ={"USERNAME": "worker"}, getlogin=lambda: "fallback"
    )
    monkeypatch.setattr(environment, "os", windows)
    assert dump.get_login() == "worker"
    windows.environ.clear()
    assert dump.get_login() == "fallback"


def test_async_factory_and_wrong_runner(caplog):
    async def ping():
        return True, "ok"

    def factory():
        return ping()

    with pytest.raises(TypeError):
        CheckRunner(cache="no")
    runner = CheckRunner(checkers=[factory])
    assert runner.run()["failed_checks"] == ["factory"]
    assert "Async checks require" in caplog.text
    result = asyncio.run(runner.run_fresh_async())["factory"]
    assert check_reduce(True, result)
