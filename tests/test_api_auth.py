import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

from semantic_blog_search.api import _require_bearer_token, create_app


@pytest.fixture(autouse=True)
def clear_api_token_env(monkeypatch):
    monkeypatch.delenv("SEMANTIC_BLOG_SEARCH_API_TOKEN", raising=False)


class FakeSearchService:
    def health(self):
        return {
            "status": "ok",
            "collection_name": "blog_chunks",
        }

    def search(self, query, top_k=None):
        return [
            {
                "title": "Test",
                "url": "/posts/test",
                "score": 0.9,
                "snippet": query,
                "source_file": "sample.md",
            }
        ]


def test_health_does_not_require_token():
    client = TestClient(create_app(_config(), search_service=FakeSearchService()))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_search_rejects_missing_token():
    client = TestClient(create_app(_config(), search_service=FakeSearchService()))

    response = client.get("/search", params={"q": "hello"})

    assert response.status_code == 401


def test_search_accepts_bearer_token():
    client = TestClient(create_app(_config(), search_service=FakeSearchService()))

    response = client.get(
        "/search",
        params={"q": "hello", "top_k": 3},
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["snippet"] == "hello"
    assert "source_file" not in response.json()["results"][0]


def test_search_rejects_wrong_token():
    client = TestClient(create_app(_config(), search_service=FakeSearchService()))

    response = client.get(
        "/search",
        params={"q": "hello"},
        headers={"Authorization": "Bearer wrong-token"},
    )

    assert response.status_code == 401


def test_search_rejects_non_ascii_wrong_token():
    try:
        _require_bearer_token("Bearer 错误-token", "test-token")
    except HTTPException as error:
        assert error.status_code == 401
    else:
        raise AssertionError("non-ASCII wrong token should be rejected")


def test_search_rejects_malformed_authorization_header():
    client = TestClient(create_app(_config(), search_service=FakeSearchService()))

    response = client.get(
        "/search",
        params={"q": "hello"},
        headers={"Authorization": "Token test-token"},
    )

    assert response.status_code == 401


def test_env_token_overrides_config_token(monkeypatch):
    monkeypatch.setenv("SEMANTIC_BLOG_SEARCH_API_TOKEN", "env-token")
    client = TestClient(create_app(_config(), search_service=FakeSearchService()))

    rejected = client.get(
        "/search",
        params={"q": "hello"},
        headers={"Authorization": "Bearer test-token"},
    )
    accepted = client.get(
        "/search",
        params={"q": "hello"},
        headers={"Authorization": "Bearer env-token"},
    )

    assert rejected.status_code == 401
    assert accepted.status_code == 200


def test_app_requires_non_default_token():
    try:
        create_app({"server": {"api_token": "change-this-token-before-deploy"}}, search_service=FakeSearchService())
    except ValueError as error:
        assert "change server.api_token" in str(error)
    else:
        raise AssertionError("create_app should reject the default token")


def _config():
    return {
        "server": {
            "api_token": "test-token",
        }
    }
