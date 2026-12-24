"""Check execution, caching and formatting without a web framework."""

import asyncio
import inspect
import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from math import ceil

_authorized_check = ContextVar("authorized_healthcheck", default=None)


def basic_exception_handler(_, e):
    return False, str(e)


def format_results(results):
    """Format a snapshot without modifying cached check timestamps."""
    now = time.time()
    checks = [
        {
            "checker": result["checker"],
            "output": result["output"],
            "passed": result["passed"],
            "duration_ms": result.get("duration_ms"),
            "checked_at": _utc_timestamp(result["timestamp"]),
            "expires_in_seconds": max(0, ceil(result["expires"] - now)),
        }
        for result in results
    ]
    durations = [check["duration_ms"] for check in checks]
    checks.sort(key=lambda result: result["passed"])
    failed = [check["checker"] for check in checks if not check["passed"]]
    return {
        "status": "failure" if failed else "success",
        "timestamp": _utc_timestamp(now),
        "summary": {
            "total": len(checks),
            "passed": len(checks) - len(failed),
            "failed": len(failed),
            "total_duration_ms": None if None in durations else round(sum(durations), 3),
        },
        "failed_checks": failed,
        "results": checks,
    }


def _utc_timestamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_reduce(passed, result):
    return passed and result.get("passed")


class CheckRunner:
    """Run checks and collect snapshots without a framework or request context."""

    def __init__(
        self,
        *,
        checkers=None,
        success_ttl=27,
        failed_ttl=9,
        cache_handler=None,
        cache=True,
        observers=(),
        log_on_failure=True,
        exception_handler=basic_exception_handler,
        details_password=None,
    ):
        self.checkers = checkers or []
        if not isinstance(cache, bool):
            raise TypeError("cache must be a boolean")
        self.observers = tuple(observers)
        self.cache_enabled = cache
        self.cache = {}
        self.cache_handler = cache_handler
        self.success_ttl = float(success_ttl or 0)
        self.failed_ttl = float(failed_ttl or 0)
        self.log_on_failure = log_on_failure
        self.exception_handler = exception_handler
        self._details_password = self._validate_password(details_password)
        self._logger = lambda: logging.getLogger("healthcheck")

    @staticmethod
    def _validate_password(password):
        if password is None:
            return None
        if not isinstance(password, str) or not password.strip():
            raise ValueError("details_password must be a nonempty string")
        return password.encode("utf-8")

    @property
    def details_protected(self):
        return self._details_password is not None

    @property
    def details_authorized(self):
        return _authorized_check.get() is self

    @contextmanager
    def _authorization(self, authorized):
        token = _authorized_check.set(self if authorized else None)
        try:
            yield
        finally:
            _authorized_check.reset(token)

    def add_check(self, func):
        self.checkers.append(func)

    def _cache_for_run(self):
        if not self.cache_enabled or self.details_authorized:
            return None
        return self.cache_handler() if self.cache_handler else self.cache

    def _cached(self, cache, key):
        if cache is None:
            return None
        result = cache.get(key)
        if result is None or result["expires"] < time.time():
            return None
        if self.details_protected and not self.details_authorized:
            return {**result, "output": "Password required"}
        return result

    def _results(self):
        cache = self._cache_for_run()
        results = []
        for check in self.checkers:
            key = check.__name__
            result = self._cached(cache, key)
            if result is None:
                result = self.run_check(check)
                if cache is not None:
                    cache[key] = result
            results.append(result)
        return sorted(results, key=lambda item: item["passed"])

    async def _results_async(self):
        cache = await asyncio.to_thread(self._cache_for_run)
        results = []
        for check in self.checkers:
            key = check.__name__
            result = await asyncio.to_thread(self._cached, cache, key)
            if result is None:
                result = await self._run_async(check, self.success_ttl, self.log_on_failure)
                if cache is not None:
                    await asyncio.to_thread(cache.__setitem__, key, result)
            results.append(result)
        return sorted(results, key=lambda item: item["passed"])

    def run(self):
        """Return a JSON-ready snapshot, using cached results when available."""
        return format_results(self._results())

    async def run_async(self):
        """Return a cached snapshot for a mix of sync and async checks."""
        return format_results(await self._results_async())

    def run_fresh(self, success_ttl=None, *, include_details=False):
        """Bypass shared caching and logging. Keep trusted results private."""
        ttl = self.success_ttl if success_ttl is None else float(success_ttl)
        with self._authorization(include_details):
            return {
                check.__name__: self._run_check(check, ttl, False, diagnostic=include_details)
                for check in self.checkers
            }

    async def run_fresh_async(self, success_ttl=None, *, include_details=False):
        ttl = self.success_ttl if success_ttl is None else float(success_ttl)
        with self._authorization(include_details):
            return {
                check.__name__: await self._run_async(
                    check, ttl, False, diagnostic=include_details
                )
                for check in self.checkers
            }

    def run_check(self, checker):
        return self._run_check(checker, self.success_ttl, self.log_on_failure)

    def _exception(self, checker, exc, diagnostic, log_on_failure):
        if log_on_failure and not self.details_protected:
            self._logger().exception("Health check %s raised an exception", checker.__name__)
        if diagnostic and self.exception_handler is basic_exception_handler:
            return False, f"{type(exc).__name__}: {exc}"
        # Existing exception handlers receive the exception class.
        return self.exception_handler(checker, type(exc))

    def _run_check(self, checker, success_ttl, log_on_failure, *, diagnostic=False):
        start = time.perf_counter()
        try:
            value = checker()
            if inspect.isawaitable(value):
                if inspect.iscoroutine(value):
                    value.close()
                raise TypeError("Async checks require run_async() or run_fresh_async()")
            passed, output = value
        except Exception as exc:
            passed, output = self._exception(checker, exc, diagnostic, log_on_failure)
        return self._result(checker, start, passed, output, success_ttl, log_on_failure)

    async def _run_async(self, checker, success_ttl, log_on_failure, *, diagnostic=False):
        start = time.perf_counter()
        try:
            if inspect.iscoroutinefunction(checker):
                value = await checker()
            else:
                value = await asyncio.to_thread(checker)
                if inspect.isawaitable(value):
                    value = await value
            passed, output = value
        except Exception as exc:
            passed, output = self._exception(checker, exc, diagnostic, log_on_failure)
        return self._result(checker, start, passed, output, success_ttl, log_on_failure)

    def _result(self, checker, start, passed, output, success_ttl, log_on_failure):
        elapsed = time.perf_counter() - start
        duration_ms = round(elapsed * 1000, 3)
        for observer in self.observers:
            try:
                observer.record(checker.__name__, passed, elapsed)
            except Exception:
                self._logger().warning("Health check telemetry failed for %s", checker.__name__)
        if self.details_protected and not self.details_authorized:
            output = "Password required"
        if not passed and log_on_failure:
            if self.details_protected:
                self._logger().error("Health check %s failed", checker.__name__)
            else:
                self._logger().error(
                    "Health check %s failed with output %s", checker.__name__, output
                )

        timestamp = time.time()
        expires = (
            timestamp + (success_ttl if passed else self.failed_ttl)
            if self.cache_enabled
            else timestamp
        )
        result = {
            "checker": checker.__name__,
            "output": output,
            "passed": passed,
            "duration_ms": duration_ms,
            "timestamp": timestamp,
            "expire_at": str(datetime.fromtimestamp(expires)),
            "expires": expires,
        }
        return result
