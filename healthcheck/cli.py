"""Local dashboard demo with simulated dependencies."""

import argparse
import os
import shutil
import time
from importlib.metadata import version
from importlib.util import find_spec

from . import HealthCheck

DEMO_PASSWORD = "demo123"


def application():
    return {
        "PROJECT": "python-healthcheck",
        "VERSION": version("python-healthcheck"),
        "hostname": "localhost",
        "STAGE": "demo",
    }


def postgres_check():
    time.sleep(0.012)
    return True, "Connection established"


def redis_cache_check():
    time.sleep(0.003)
    return True, "PONG"


def payment_gateway_check():
    time.sleep(0.125)
    return False, "Upstream request timed out"


def healthy_gateway_check():
    time.sleep(0.035)
    return True, "Gateway reachable"


def create_demo():
    from flask import Flask, redirect

    app = Flask(__name__)

    @app.get("/")
    def index():
        return redirect("/healthcheck")

    HealthCheck(
        app,
        "/healthcheck",
        application=application,
        checkers=[postgres_check, redis_cache_check, payment_gateway_check],
        details_password=DEMO_PASSWORD,
        log_on_failure=False,
    )
    HealthCheck(
        app,
        "/healthy",
        endpoint="healthy",
        application=application,
        checkers=[postgres_check, redis_cache_check, healthy_gateway_check],
    )
    return app


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python-healthcheck", description=__doc__)
    commands = parser.add_subparsers(required=True)
    demo = commands.add_parser("demo", help="Serve the sample dashboard on localhost")
    demo.add_argument("--port", type=int, default=8080, help="Local port (default 8080)")
    port = parser.parse_args(argv).port
    if not 1 <= port <= 65535:
        demo.error("port must be between 1 and 65535")

    if find_spec("flask") is None:
        # uvx initially installs the base wheel. Reuse the same release with
        # its Flask extra in an isolated tool environment.
        uv = shutil.which("uv")
        if not uv:
            demo.error(
                'Install the demo dependencies with pip install "python-healthcheck[flask]"'
            )
        package = f"python-healthcheck[flask]=={version('python-healthcheck')}"
        return os.execv(
            uv,
            [
                uv,
                "tool",
                "run",
                "--isolated",
                "--from",
                package,
                "python-healthcheck",
                "demo",
                "--port",
                str(port),
            ],
        )

    app = create_demo()
    url = f"http://127.0.0.1:{port}"
    print(f"Simulated failure (HTTP 500)  {url}/healthcheck")
    print(f"Demo password                 {DEMO_PASSWORD}")
    print(f"All checks passing (HTTP 200) {url}/healthy")
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, load_dotenv=False)
