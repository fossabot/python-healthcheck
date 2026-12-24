import asyncio
import json
import subprocess
import sys

import pytest

from healthcheck import CheckRunner, HealthCheck, format_results


def test_standalone_import_and_execution():
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            """
import sys
from healthcheck import CheckRunner
assert CheckRunner(checkers=[lambda: (True, "ok")]).run()["status"] == "success"
assert not {"flask", "werkzeug", "jinja2", "fastapi", "django"}.intersection(sys.modules)
""",
        ],
        check=True,
    )


def test_snapshot_cache_expiry_and_diagnostics():
    calls = []
    cache = {}

    def db():
        calls.append(1)
        return False, {"detail": "private"}

    def ping():
        return True, "ok"

    health = CheckRunner(
        checkers=[ping, db],
        cache_handler=lambda: cache,
        details_password="fixture",
        log_on_failure=False,
    )
    first = health.run()
    assert first["failed_checks"] == ["db"]
    assert first["results"][0]["checker"] == "db"
    assert "private" not in json.dumps([first, cache])
    health.run()
    assert len(calls) == 1
    cache["db"]["expires"] = 0
    health.run()
    assert len(calls) == 2
    private = health.run_fresh(include_details=True)
    assert private["db"]["output"] == {"detail": "private"}
    assert "private" not in json.dumps(cache)
    assert not health.details_authorized


def test_async_results_and_authorization_isolation():
    health = HealthCheck(details_password="fixture", log_on_failure=False)

    async def db():
        await asyncio.sleep(0)
        return True, health.details_authorized

    def sync():
        return True, health.details_authorized

    async def broken():
        raise ValueError("diagnostic")

    for check in (sync, db, broken):
        health.add_check(check)

    async def exercise():
        private, public = await asyncio.gather(
            health.run_fresh_async(include_details=True), health.run_async()
        )
        assert private["db"]["output"] is private["sync"]["output"] is True
        assert private["broken"]["output"] == "ValueError: diagnostic"
        assert format_results(private.values())["failed_checks"] == ["broken"]
        assert public["failed_checks"] == ["broken"]
        assert all(row["output"] == "Password required" for row in public["results"])
        assert not health.details_authorized

    asyncio.run(exercise())


def test_cancelled_check_propagates():
    async def cancelled():
        raise asyncio.CancelledError

    health = HealthCheck(checkers=[cancelled])
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(health.run_async())
    assert not health.cache


def test_disabled_cache_skips_provider_and_memory():
    calls = []

    def check():
        calls.append(1)
        return len(calls) % 2 == 0, len(calls)

    runner = CheckRunner(
        checkers=[check],
        cache=False,
        log_on_failure=False,
        cache_handler=lambda: pytest.fail("unexpected cache access"),
    )
    for index, run in enumerate(
        [
            runner.run,
            runner.run,
            lambda: asyncio.run(runner.run_async()),
            lambda: asyncio.run(runner.run_async()),
        ],
        1,
    ):
        row = run()["results"][0]
        assert row["output"] == index
        assert row["expires_in_seconds"] == 0
    assert runner.cache == {}
