from importlib.metadata import version
from unittest.mock import Mock

import pytest
from flask import Flask

from healthcheck import cli


def test_demo_server(monkeypatch):
    run = Mock()
    monkeypatch.setattr(Flask, "run", run)
    cli.main(["demo"])
    run.assert_called_once_with(
        host="127.0.0.1", port=8080, debug=False, use_reloader=False, load_dotenv=False
    )
    client = cli.create_demo().test_client()
    response = client.get("/", follow_redirects=True)
    assert response.status_code == 500
    assert response.json["failed_checks"] == ["payment_gateway_check"]
    assert response.json["application"]["VERSION"] == version("python-healthcheck")
    assert b"Upstream request timed out" not in response.data
    unlocked = client.get(
        "/healthcheck", headers={"Accept": "text/html"}, auth=("healthcheck", cli.DEMO_PASSWORD)
    )
    assert b"Upstream request timed out" in unlocked.data
    healthy = client.get("/healthy")
    assert healthy.status_code == 200
    assert healthy.json["summary"]["passed"] == 3


def test_demo_bootstrap(monkeypatch, capsys):
    monkeypatch.setattr(cli, "find_spec", lambda name: None)
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit):
        cli.main(["demo", "--port", "65536"])
    assert "port must be" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["demo"])
    assert "python-healthcheck[flask]" in capsys.readouterr().err

    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/uv")
    execute = Mock()
    monkeypatch.setattr(cli.os, "execv", execute)
    cli.main(["demo", "--port", "9000"])
    execute.assert_called_once_with(
        "/bin/uv",
        [
            "/bin/uv",
            "tool",
            "run",
            "--isolated",
            "--from",
            f"python-healthcheck[flask]=={version('python-healthcheck')}",
            "python-healthcheck",
            "demo",
            "--port",
            "9000",
        ],
    )
