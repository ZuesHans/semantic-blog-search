import os
import secrets

from fastapi import FastAPI, Header, HTTPException, Query, status

from semantic_blog_search.searcher import SearchService


TOKEN_ENV_VAR = "SEMANTIC_BLOG_SEARCH_API_TOKEN"
DEFAULT_API_TOKEN = "change-this-token-before-deploy"
PUBLIC_RESULT_FIELDS = ("title", "url", "score", "snippet")


def create_app(config: dict, search_service: SearchService | None = None) -> FastAPI:
    """Create the FastAPI app and load the search service once."""
    app = FastAPI(title="semantic-blog-search")
    search_service = search_service or SearchService(config)
    api_token = _load_api_token(config)

    @app.get("/health")
    def health():
        return search_service.health()

    @app.get("/search")
    def search(
        q: str = Query(..., min_length=1),
        top_k: int | None = Query(default=None, ge=1, le=50),
        authorization: str | None = Header(default=None),
    ):
        _require_bearer_token(authorization, api_token)

        query = q.strip()
        if not query:
            raise HTTPException(status_code=400, detail="q cannot be empty")

        results = [
            _public_result(result)
            for result in search_service.search(query=query, top_k=top_k)
        ]
        return {
            "query": query,
            "count": len(results),
            "results": results,
        }

    return app


def _load_api_token(config: dict) -> str:
    env_token = os.environ.get(TOKEN_ENV_VAR, "").strip()
    config_token = str(config.get("server", {}).get("api_token", "")).strip()
    token = env_token or config_token
    if not token:
        raise ValueError(f"Missing {TOKEN_ENV_VAR} or server.api_token in config.yaml")
    if token == DEFAULT_API_TOKEN:
        raise ValueError(
            f"Please set {TOKEN_ENV_VAR} or change server.api_token "
            "before starting the API server"
        )
    return token


def _require_bearer_token(authorization: str | None, api_token: str):
    scheme, separator, supplied_token = (authorization or "").partition(" ")
    if scheme != "Bearer" or not separator or not supplied_token:
        _raise_unauthorized()

    if not secrets.compare_digest(
        supplied_token.encode("utf-8"),
        api_token.encode("utf-8"),
    ):
        _raise_unauthorized()


def _raise_unauthorized():
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Unauthorized",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _public_result(result: dict) -> dict:
    return {field: result[field] for field in PUBLIC_RESULT_FIELDS if field in result}
