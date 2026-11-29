"""Protocol and adapter tests for mounting PhageRAG read-only tools into Domain KG MCP."""

from __future__ import annotations

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from domain_kg.adapters.phagerag import PhageRagAdapter
from domain_kg.app import create_app
from domain_kg.settings import Settings
from domain_kg.transport.errors import SafeMCPServer
from domain_kg.transport.mcp_common import MCPTools
from domain_kg.transport.mcp_phagerag import register_phagerag_tools

PHAGERAG_TOOLS = {
    "domain_kg_phagerag_rag_query",
    "domain_kg_phagerag_search_entities",
    "domain_kg_phagerag_query_subgraph",
    "domain_kg_phagerag_get_entity_evidence",
    "domain_kg_phagerag_browse_hierarchy",
    "domain_kg_phagerag_graph_topology",
    "domain_kg_phagerag_get_document",
}


def _mock_phagerag_transport(captured_auth: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        captured_auth.append(request.headers.get("authorization", ""))
        path = request.url.path
        if path == "/api/rag/query":
            return httpx.Response(
                200,
                json={
                    "query": "CRISPR phage",
                    "mode": "mix",
                    "answer": "CRISPR-Cas defends bacteria against phages [1].",
                    "references": [{"reference_id": "1", "file_path": "phage.md", "shard": "00"}],
                    "shards_total": 8,
                    "shards_ok": 8,
                    "partial": False,
                    "elapsed_seconds": 1.25,
                    "shards": [{"shard": "00", "ok": True, "elapsed_seconds": 0.4}],
                    "related_entities": [
                        {
                            "id": "e-1",
                            "source_id": "CRISPR",
                            "name": "CRISPR",
                            "entity_type": "system",
                            "description": "Defense system",
                            "degree": 120,
                            "source_shards": ["00", "07"],
                            "evidence_count": 30,
                            "score": 1.0,
                            "match_reason": "exact_name",
                        }
                    ],
                },
            )
        if path == "/api/entities/search":
            return httpx.Response(
                200,
                json={
                    "query": "CRISPR",
                    "graph_version": "full-00-07-deg1-v1",
                    "total": 1,
                    "items": [
                        {
                            "id": "e-1",
                            "source_id": "CRISPR",
                            "name": "CRISPR",
                            "entity_type": "system",
                            "description": "Defense system",
                            "degree": 120,
                            "source_shards": ["00"],
                            "evidence_count": 30,
                            "score": 1.0,
                            "match_reason": "exact_name",
                        }
                    ],
                },
            )
        if path == "/api/query-subgraph":
            return httpx.Response(
                200,
                json={
                    "query": "CRISPR",
                    "graph_version": "full-00-07-deg1-v1",
                    "focus_entity_id": "e-1",
                    "seed_entity_ids": ["e-1"],
                    "nodes": [
                        {
                            "id": "e-1",
                            "source_id": "CRISPR",
                            "name": "CRISPR",
                            "entity_type": "system",
                            "description": "Defense",
                            "degree": 120,
                            "rank": 1,
                            "source_shards": ["00"],
                            "evidence_count": 30,
                        }
                    ],
                    "edges": [],
                    "truncated": False,
                    "truncation_reasons": [],
                },
            )
        if path == "/api/entities/e-1/evidence":
            return httpx.Response(
                200,
                json={
                    "graph_version": "full-00-07-deg1-v1",
                    "total": 1,
                    "items": [
                        {
                            "chunk_id": "chk-1",
                            "document_id": "doc-1",
                            "shard_id": "00",
                            "file_path": "phage.md",
                            "content": "CRISPR spacer acquisition.",
                            "status": "resolved",
                        }
                    ],
                },
            )
        if path == "/api/hierarchy":
            return httpx.Response(
                200,
                json={
                    "graph_version": "full-00-07-deg1-v1",
                    "hierarchy_version": "hierarchy-v1",
                    "total": 1,
                    "next_cursor": None,
                    "breadcrumb": [],
                    "items": [
                        {
                            "id": "component:0",
                            "parent_id": None,
                            "level": 0,
                            "kind": "component",
                            "member_count": 50000,
                            "name": "Component 1 · CRISPR / Cas9 / Phage",
                        }
                    ],
                    "edges": [],
                },
            )
        if path == "/api/graph/topology":
            return httpx.Response(
                200,
                json={
                    "graph_version": "full-00-07-deg1-v1",
                    "analysis_version": "topo-v1",
                    "nodes": 1329498,
                    "edges": 3103803,
                    "isolated_nodes": 0,
                    "degree_one_nodes": 748980,
                    "avg_degree": 4.6691,
                    "median_degree": 1.0,
                    "p90_degree": 8,
                    "p95_degree": 14,
                    "max_degree": 12000,
                    "density": 3.5e-6,
                    "component_count": 39199,
                    "largest_component_nodes": 1233880,
                    "largest_component_ratio": 0.928,
                    "max_core_number": 45,
                    "community_count": 250,
                    "shard_count": 8,
                    "degree_buckets": [
                        {
                            "label": "1",
                            "min_degree": 1,
                            "max_degree": 1,
                            "node_count": 748980,
                            "ratio": 0.563,
                        }
                    ],
                    "shard_stats": [{"shard_id": "00", "nodes": 200000, "edges": 400000}],
                },
            )
        if path == "/api/documents/lookup":
            return httpx.Response(
                200,
                json={
                    "document_id": "doc-1",
                    "shard_id": "00",
                    "file_path": "phage.md",
                    "title": "CRISPR-Cas Phage Defense",
                    "chunk_count": 4,
                    "content_markdown": "# CRISPR-Cas\nFull paper markdown content.",
                    "graph_version": "full-00-07-clean-v1",
                },
            )
        return httpx.Response(503, json={"detail": "upstream down"})

    return httpx.MockTransport(handler)


async def test_phagerag_mcp_tools_schema_and_end_to_end() -> None:
    captured_auth: list[str] = []
    adapter = PhageRagAdapter(
        "http://phagerag.local:19681",
        read_token="phagerag-secret",
        transport=_mock_phagerag_transport(captured_auth),
    )
    server = SafeMCPServer("phagerag-mcp-fixture")
    context = MCPTools(server, None)
    register_phagerag_tools(context, adapter)

    tools = {item.name: item for item in await server.list_tools()}
    assert set(tools) == PHAGERAG_TOOLS
    for tool in tools.values():
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.input_schema["additionalProperties"] is False

    rag = await server.call_tool(
        "domain_kg_phagerag_rag_query",
        {"command": {"query": "CRISPR phage", "mode": "mix"}},
    )
    assert not rag.is_error
    assert rag.structured_content["shards_ok"] == 8
    assert "CRISPR-Cas" in rag.structured_content["answer"]

    search = await server.call_tool(
        "domain_kg_phagerag_search_entities",
        {"query": "CRISPR", "limit": 5},
    )
    assert not search.is_error
    assert search.structured_content["items"][0]["name"] == "CRISPR"

    subgraph = await server.call_tool(
        "domain_kg_phagerag_query_subgraph",
        {"query": "CRISPR", "node_limit": 10, "edge_limit": 20, "max_hops": 1},
    )
    assert not subgraph.is_error
    assert subgraph.structured_content["focus_entity_id"] == "e-1"

    evidence = await server.call_tool(
        "domain_kg_phagerag_get_entity_evidence",
        {"identifier": "e-1", "limit": 5},
    )
    assert not evidence.is_error
    assert evidence.structured_content["items"][0]["chunk_id"] == "chk-1"

    hierarchy = await server.call_tool("domain_kg_phagerag_browse_hierarchy", {})
    assert not hierarchy.is_error
    assert hierarchy.structured_content["items"][0]["name"].startswith("Component 1")

    topology = await server.call_tool("domain_kg_phagerag_graph_topology", {})
    assert not topology.is_error
    assert topology.structured_content["nodes"] == 1329498
    assert topology.structured_content["isolated_nodes"] == 0

    document = await server.call_tool(
        "domain_kg_phagerag_get_document",
        {"file_path": "phage.md", "shard_id": "00"},
    )
    assert not document.is_error
    assert document.structured_content["title"] == "CRISPR-Cas Phage Defense"
    assert "Full paper markdown" in document.structured_content["content_markdown"]


    assert captured_auth and all(h == "Bearer phagerag-secret" for h in captured_auth)


async def test_phagerag_adapter_maps_upstream_503_to_retryable_backend_unavailable() -> None:
    adapter = PhageRagAdapter(
        "http://phagerag.local:19681",
        transport=httpx.MockTransport(lambda _req: httpx.Response(503)),
    )
    server = SafeMCPServer("phagerag-error-fixture")
    register_phagerag_tools(MCPTools(server, None), adapter)
    res = await server.call_tool("domain_kg_phagerag_graph_topology", {})
    assert res.is_error
    assert res.structured_content["code"] == "BACKEND_UNAVAILABLE"
    assert res.structured_content["retryable"] is True
    assert "HTTP 503" in res.structured_content["message"]



def test_phagerag_only_standalone_mcp_app_with_bearer_auth() -> None:
    captured_auth: list[str] = []
    adapter = PhageRagAdapter(
        "http://phagerag.local:19681",
        read_token="phagerag-secret",
        transport=_mock_phagerag_transport(captured_auth),
    )
    settings = Settings(
        phagerag_only=True,
        phagerag_api_url="http://phagerag.local:19681",
        phagerag_mcp_token=SecretStr("mcp-static-secret"),
    )
    app = create_app(settings, phagerag_adapter=adapter)
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["mode"] == "phagerag_only"
        assert health.json()["auth"] == "bearer"

        # Unauthenticated MCP call is rejected when static token is set.
        unauth = client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert unauth.status_code == 401

        auth_headers = {**headers, "Authorization": "Bearer mcp-static-secret"}
        init = client.post(
            "/mcp",
            headers=auth_headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            },
        )
        assert init.status_code == 200

        listed = client.post(
            "/mcp",
            headers=auth_headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        assert listed.status_code == 200
        tool_names = {t["name"] for t in listed.json()["result"]["tools"]}
        assert tool_names == PHAGERAG_TOOLS

        called = client.post(
            "/mcp",
            headers=auth_headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "domain_kg_phagerag_graph_topology", "arguments": {}},
            },
        )
        assert called.status_code == 200
        result = called.json()["result"]
        assert result["isError"] is False
        assert result["structuredContent"]["nodes"] == 1329498
