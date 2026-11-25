"""Typed read-only MCP tools exposing a mounted PhageRAG instance inside Domain KG."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from mcp.types import CallToolResult
from pydantic import Field

from domain_kg.adapters.phagerag import (
    PhageRagAdapter,
    PhageRagDocumentOutput,
    PhageRagEntitySearchOutput,
    PhageRagEvidenceOutput,
    PhageRagHierarchyOutput,
    PhageRagQueryCommand,
    PhageRagQueryOutput,
    PhageRagSubgraphOutput,
    PhageRagTopologyOutput,
)
from domain_kg.identity.models import Action
from domain_kg.transport.mcp_common import MCPTools, output


def register_phagerag_tools(
    context: MCPTools,
    adapter: PhageRagAdapter,
    *,
    require_access: bool = True,
) -> None:
    tool, access = context.tool, context.access

    async def _guard(org_id: UUID | None) -> None:
        if require_access:
            await access((), Action.LIST_KGS, org_id)

    @tool("phagerag_rag_query", read=True, external=True)
    async def phagerag_rag_query(
        command: PhageRagQueryCommand,
        org_id: UUID | None = None,
    ) -> Annotated[CallToolResult, PhageRagQueryOutput]:
        """Run a concurrent multi-shard LightRAG query against the mounted PhageRAG service."""
        await _guard(org_id)
        result = await adapter.rag_query(command)
        summary = (
            f"Answered across {result.shards_ok}/{result.shards_total} shards "
            f"({len(result.references)} references, "
            f"{len(result.related_entities)} linked entities)."
        )
        return output(result, summary)

    @tool("phagerag_search_entities", read=True)
    async def phagerag_search_entities(
        query: Annotated[str, Field(min_length=1, max_length=300)],
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
        org_id: UUID | None = None,
    ) -> Annotated[CallToolResult, PhageRagEntitySearchOutput]:
        """Search entities in the mounted PhageRAG Neo4j knowledge graph."""
        await _guard(org_id)
        result = await adapter.search_entities(query, limit=limit)
        return output(result, f"Found {len(result.items)} PhageRAG entities for '{query}'.")

    @tool("phagerag_query_subgraph", read=True)
    async def phagerag_query_subgraph(
        query: Annotated[str, Field(min_length=1, max_length=300)],
        node_limit: Annotated[int, Field(ge=1, le=50)] = 20,
        edge_limit: Annotated[int, Field(ge=1, le=100)] = 40,
        max_hops: Annotated[int, Field(ge=1, le=2)] = 1,
        org_id: UUID | None = None,
    ) -> Annotated[CallToolResult, PhageRagSubgraphOutput]:
        """Retrieve a bounded question-driven knowledge graph subgraph from PhageRAG."""
        await _guard(org_id)
        result = await adapter.query_subgraph(
            query,
            node_limit=node_limit,
            edge_limit=edge_limit,
            max_hops=max_hops,
        )
        return output(
            result,
            f"Subgraph has {len(result.nodes)} nodes and {len(result.edges)} edges.",
        )

    @tool("phagerag_get_entity_evidence", read=True)
    async def phagerag_get_entity_evidence(
        identifier: Annotated[str, Field(min_length=1, max_length=512)],
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
        offset: Annotated[int, Field(ge=0)] = 0,
        org_id: UUID | None = None,
    ) -> Annotated[CallToolResult, PhageRagEvidenceOutput]:
        """Fetch paginated source-chunk evidence for a PhageRAG entity."""
        await _guard(org_id)
        result = await adapter.get_entity_evidence(identifier, limit=limit, offset=offset)
        return output(
            result,
            f"Returned {len(result.items)} of {result.total} evidence chunks.",
        )

    @tool("phagerag_get_document", read=True)
    async def phagerag_get_document(
        document_id: str | None = None,
        file_path: str | None = None,
        shard_id: str | None = None,
        max_chars: Annotated[int, Field(ge=500, le=100_000)] = 24_000,
        org_id: UUID | None = None,
    ) -> Annotated[CallToolResult, PhageRagDocumentOutput]:
        """Fetch the reconstructed Markdown text of a linked PhageRAG source document."""
        await _guard(org_id)
        result = await adapter.get_document(
            document_id=document_id,
            file_path=file_path,
            shard_id=shard_id,
            max_chars=max_chars,
        )
        summary = (
            f"Document '{result.title}' "
            f"({result.chunk_count} chunks, {len(result.content_markdown)} chars)."
        )
        return output(result, summary)

    @tool("phagerag_browse_hierarchy", read=True)
    async def phagerag_browse_hierarchy(
        parent_id: str | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
        org_id: UUID | None = None,
    ) -> Annotated[CallToolResult, PhageRagHierarchyOutput]:
        """Browse bounded-fanout hierarchy clusters and leaf entities in PhageRAG."""
        await _guard(org_id)
        result = await adapter.browse_hierarchy(
            parent_id=parent_id,
            cursor=cursor,
            limit=limit,
        )
        return output(
            result,
            f"Hierarchy page returned {len(result.items)} of {result.total} items.",
        )

    @tool("phagerag_graph_topology", read=True)
    async def phagerag_graph_topology(
        org_id: UUID | None = None,
    ) -> Annotated[CallToolResult, PhageRagTopologyOutput]:
        """Return PhageRAG global topology statistics and node degree distribution."""
        await _guard(org_id)
        result = await adapter.graph_topology()
        return output(
            result,
            f"PhageRAG graph {result.graph_version}: {result.nodes} nodes, {result.edges} edges.",
        )
