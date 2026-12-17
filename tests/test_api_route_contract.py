"""Ensure frontend aliases keep the same declared access controls."""
from fastapi.routing import APIRoute

from smartlit.api import create_app
from smartlit.config import SmartLitConfig


def test_aliases_keep_original_route_dependencies(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = SmartLitConfig()
    config.api.auth_token = "synthetic-test-token"
    routes = {
        (route.path, method): route
        for route in create_app(config=config).routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }
    protected = [
        (path, method, route)
        for (path, method), route in routes.items()
        if not path.startswith("/api/") and route.dependencies
    ]
    assert protected
    for path, method, route in protected:
        assert routes[("/api" + path, method)].dependencies == route.dependencies
    modeled = [(path, method, route) for (path, method), route in routes.items()
               if not path.startswith("/api/") and route.response_model is not None]
    assert modeled
    for path, method, route in modeled:
        assert routes[("/api" + path, method)].response_model is route.response_model
