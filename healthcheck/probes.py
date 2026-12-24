"""Dependency-free Kubernetes probe definitions for the optional web adapters."""

from . import HealthCheck


class _Probe(HealthCheck):
    """Serve status only, including when a client requests HTML."""

    def __init__(self, checks, observers):
        super().__init__(
            checkers=list(checks),
            cache=False,
            log_on_failure=False,
            failed_status=503,
            observers=observers,
        )

    def probe_response(self, passed):
        return (
            "ok" if passed else "failed",
            200 if passed else 503,
            {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"},
        )


class KubernetesProbes:
    """Bind explicitly selected, uncached probe groups. Omitted probes have no route."""

    def __init__(self, *, liveness=None, readiness=None, startup=None, observers=()):
        self.routes = {}
        for name, checks in (("livez", liveness), ("readyz", readiness), ("startupz", startup)):
            if checks is not None:
                self.routes[name] = _Probe(checks, observers)
        if not self.routes:
            raise ValueError("Configure at least one probe")

    def init_app(self, app, prefix=""):
        """Attach probes to a Flask or FastAPI application."""
        for name, probe in self.routes.items():
            if hasattr(app, "add_url_rule"):
                probe.options["endpoint"] = f"healthcheck_{name}"
            probe.init_app(app, f"{prefix.rstrip('/')}/{name}")

    def django_urls(self):
        """Return Django URL patterns suitable for include()."""
        from django.urls import path

        return [
            path(name, probe.as_django_view(), name=f"healthcheck_{name}")
            for name, probe in self.routes.items()
        ]
