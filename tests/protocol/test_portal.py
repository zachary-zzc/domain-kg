from fastapi.testclient import TestClient

from domain_kg.app import create_app
from domain_kg.settings import Settings


def test_public_portal_lists_the_demo_without_data_and_has_build_and_guide() -> None:
    settings = Settings(_env_file=None, oidc_client_id="")
    with TestClient(create_app(settings), headers={"Accept-Language": "zh-CN"}) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert home.headers["Content-Language"] == "zh-CN"
        assert 'href="/knowledge-bases"' in home.text
        assert 'href="/guide"' in home.text
        assert 'href="/admin"' in home.text
        catalog = client.get("/knowledge-bases")
        assert catalog.status_code == 200
        assert 'href="/knowledge-bases/phage"' in catalog.text
        case = client.get("/knowledge-bases/phage")
        assert case.status_code == 200
        assert "等待数据同步" in case.text
        assert "phageagent.deepomics.org/phage-kg/atlas/" in case.text
        assert client.get("/guide").status_code == 200
        assert client.get("/knowledge-bases/unavailable").status_code == 404


def test_registration_is_off_by_default() -> None:
    settings = Settings(_env_file=None, oidc_client_id="")
    with TestClient(create_app(settings)) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert 'href="/auth/register"' not in page.text


def test_standalone_proxy_requires_a_bearer_token() -> None:
    settings = Settings(
        _env_file=None, phagerag_only=True, phagerag_api_url="http://127.0.0.1:19681"
    )
    import pytest

    with pytest.raises(ValueError, match="DOMAIN_KG_PHAGERAG_MCP_TOKEN"):
        create_app(settings)


async def test_registration_uses_the_existing_pkce_and_oidc_state() -> None:
    from types import SimpleNamespace
    from urllib.parse import parse_qs, urlsplit

    import httpx
    from fastapi import FastAPI

    from domain_kg.identity.routes import IdentityRuntime, identity_router

    pending = []

    async def remember(value):
        pending.append(value)

    repository = SimpleNamespace(
        database=SimpleNamespace(oidc_states=SimpleNamespace(insert_one=remember))
    )
    issuer = "https://identity.example/realms/domain-kg"
    metadata = {
        "issuer": issuer,
        "authorization_endpoint": issuer + "/authorize",
        "token_endpoint": issuer + "/token",
        "jwks_uri": issuer + "/keys",
    }
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=metadata))
    ) as provider:
        app = FastAPI()
        runtime = IdentityRuntime(
            Settings(
                _env_file=None,
                oidc_client_id="console",
                oidc_issuer=issuer,
                oidc_registration_enabled=True,
            ),
            repository,
            provider,
        )
        app.include_router(identity_router(runtime))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            result = await client.get("/auth/register")
            assert result.status_code == 303
            parameters = parse_qs(urlsplit(result.headers["location"]).query)
            assert parameters["prompt"] == ["create"]
            assert parameters["code_challenge_method"] == ["S256"]
            assert pending[0]["registration"] is True
            assert "domain_kg_login" in result.cookies
