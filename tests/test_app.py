"""Smoke test: every page route renders and the layout registers all pages."""
import dash
import pytest

import app as app_module


@pytest.fixture(scope="module")
def client():
    return app_module.server.test_client()


@pytest.mark.parametrize("path", ["/", "/variance-bridge", "/portfolio", "/cost-centers", "/model-rules"])
def test_routes_render(client, path):
    assert client.get(path).status_code == 200


def test_five_pages_registered():
    names = {p["name"] for p in dash.page_registry.values()}
    assert {"Executive summary", "Variance bridge", "Product portfolio",
            "Cost center drill-down", "Model & rules"} <= names
