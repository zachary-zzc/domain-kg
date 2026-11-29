"""Read-only HTTP adapter mounting PhageRAG (Neo4j KG + 8-shard RAG) into Domain KG MCP."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import quote

import httpx
from pydantic import Field

from domain_kg.errors import DomainError, ErrorCode
from domain_kg.models import FrozenModel


class PhageRagShardStatus(FrozenModel):
    shard: str
    ok: bool
    elapsed_seconds: float | None = None
    status_code: int | None = None
    error: str | None = None


class PhageRagReference(FrozenModel):
    reference_id: str
    file_path: str
    shard: str | None = None


class PhageRagEntityHit(FrozenModel):
    id: str
    source_id: str
    name: str
    entity_type: str = ""
    description: str = ""
    degree: int = 0
    source_shards: tuple[str, ...] = ()
    evidence_count: int = 0
    score: float = 0.0
    match_reason: str = ""


class PhageRagQueryOutput(FrozenModel):
    query: str
    mode: str
    answer: str
    references: tuple[PhageRagReference, ...] = ()
    shards_total: int = 0
    shards_ok: int = 0
    partial: bool = False
    elapsed_seconds: float = 0.0
    shards: tuple[PhageRagShardStatus, ...] = ()
    related_entities: tuple[PhageRagEntityHit, ...] = ()


class PhageRagEntitySearchOutput(FrozenModel):
    query: str
    graph_version: str
    total: int
    items: tuple[PhageRagEntityHit, ...] = ()


class PhageRagSubgraphNode(FrozenModel):
    id: str
    source_id: str
    name: str
    entity_type: str = ""
    description: str = ""
    degree: int = 0
    rank: int = 0
    source_shards: tuple[str, ...] = ()
    evidence_count: int = 0


class PhageRagSubgraphEdge(FrozenModel):
    edge_key: str
    start_id: str
    end_id: str
    description: str = ""
    occurrence_count: int = 0
    evidence_count: int = 0
    relationship_source_shards: tuple[str, ...] = ()


class PhageRagSubgraphOutput(FrozenModel):
    query: str
    graph_version: str
    focus_entity_id: str | None = None
    seed_entity_ids: tuple[str, ...] = ()
    nodes: tuple[PhageRagSubgraphNode, ...] = ()
    edges: tuple[PhageRagSubgraphEdge, ...] = ()
    truncated: bool = False
    truncation_reasons: tuple[str, ...] = ()


class PhageRagEvidenceItem(FrozenModel):
    chunk_id: str
    document_id: str = ""
    shard_id: str = ""
    file_path: str = ""
    content: str = ""
    status: str = ""


class PhageRagEvidenceOutput(FrozenModel):
    identifier: str
    graph_version: str
    total: int
    items: tuple[PhageRagEvidenceItem, ...] = ()


class PhageRagDocumentOutput(FrozenModel):
    document_id: str
    file_path: str
    shard_id: str
    title: str
    chunk_count: int = 0
    content_markdown: str = ""
    truncated: bool = False
    graph_version: str = ""


class PhageRagHierarchyItem(FrozenModel):
    id: str
    parent_id: str | None = None
    level: int = 0
    kind: Literal["component", "community", "entity"]
    member_count: int = 1
    name: str | None = None
    entity_type: str | None = None


class PhageRagHierarchyEdge(FrozenModel):
    source_id: str
    target_id: str
    edge_count: int = 1


class PhageRagHierarchyOutput(FrozenModel):
    graph_version: str
    hierarchy_version: str
    total: int
    next_cursor: str | None = None
    breadcrumb: tuple[PhageRagHierarchyItem, ...] = ()
    items: tuple[PhageRagHierarchyItem, ...] = ()
    edges: tuple[PhageRagHierarchyEdge, ...] = ()


class PhageRagDegreeBucket(FrozenModel):
    label: str
    min_degree: int
    max_degree: int | None = None
    node_count: int
    ratio: float


class PhageRagShardStat(FrozenModel):
    shard_id: str
    nodes: int
    edges: int


class PhageRagTopologyOutput(FrozenModel):
    graph_version: str
    analysis_version: str
    nodes: int
    edges: int
    isolated_nodes: int
    degree_one_nodes: int
    avg_degree: float
    median_degree: float
    p90_degree: int
    p95_degree: int
    max_degree: int
    density: float
    component_count: int
    largest_component_nodes: int
    largest_component_ratio: float
    max_core_number: int
    community_count: int
    shard_count: int
    degree_buckets: tuple[PhageRagDegreeBucket, ...] = ()
    shard_stats: tuple[PhageRagShardStat, ...] = ()


class PhageRagQueryCommand(FrozenModel):
    query: str = Field(min_length=2, max_length=2000)
    mode: Literal["mix", "hybrid", "local", "global", "naive"] = "mix"
    top_k: int = Field(default=5, ge=1, le=50)
    max_chunks: int = Field(default=40, ge=1, le=200)
    max_references: int = Field(default=60, ge=1, le=200)
    include_subgraph_links: bool = True


class PhageRagAdapter:
    """Async read-only client forwarding MCP requests to PhageRAG's FastAPI service."""

    def __init__(
        self,
        base_url: str,
        *,
        read_token: str = "",
        timeout_seconds: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        cleaned = base_url.strip().rstrip("/")
        if not cleaned:
            raise ValueError("PhageRAG API URL must be non-empty")
        self._base_url = cleaned
        self._read_token = read_token.strip()
        self._timeout = float(timeout_seconds)
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._read_token:
            headers["Authorization"] = f"Bearer {self._read_token}"
        return headers

    async def _request(
        self,
        method: Literal["GET", "POST"],
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        timeout = httpx.Timeout(self._timeout)
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                transport=self._transport,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.request(
                    method,
                    f"{self._base_url}{path}",
                    headers=self._headers(),
                    params=params,
                    json=json_body,
                )
        except httpx.TimeoutException as error:
            raise DomainError(
                ErrorCode.BACKEND_UNAVAILABLE,
                "PhageRAG upstream request timed out.",
                retryable=True,
            ) from error
        except httpx.HTTPError as error:
            raise DomainError(
                ErrorCode.BACKEND_UNAVAILABLE,
                "PhageRAG upstream service is unreachable.",
                retryable=True,
            ) from error

        if response.status_code == 404:
            raise DomainError(
                ErrorCode.RESOURCE_NOT_ACCESSIBLE,
                "Requested PhageRAG resource was not found.",
            )
        if response.status_code in {400, 422}:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                "PhageRAG rejected the request parameters.",
            )
        if response.status_code == 429:
            raise DomainError(
                ErrorCode.QUOTA_EXCEEDED,
                "PhageRAG rate limit exceeded.",
                retryable=True,
            )
        if response.status_code >= 400:
            raise DomainError(
                ErrorCode.BACKEND_UNAVAILABLE,
                f"PhageRAG returned HTTP {response.status_code}.",
                retryable=response.status_code >= 500,
            )

        payload = response.json()
        if not isinstance(payload, dict):
            raise DomainError(
                ErrorCode.BACKEND_UNAVAILABLE,
                "PhageRAG returned an unexpected response payload.",
                retryable=True,
            )
        return payload

    async def rag_query(self, command: PhageRagQueryCommand) -> PhageRagQueryOutput:
        data = await self._request(
            "POST",
            "/api/rag/query",
            json_body=command.model_dump(mode="json"),
        )
        return PhageRagQueryOutput(
            query=str(data.get("query", command.query)),
            mode=str(data.get("mode", command.mode)),
            answer=str(data.get("answer", "")),
            references=tuple(
                PhageRagReference(
                    reference_id=str(item.get("reference_id", "")),
                    file_path=str(item.get("file_path", "")),
                    shard=str(item["shard"]) if item.get("shard") is not None else None,
                )
                for item in data.get("references", [])
                if isinstance(item, dict)
            ),
            shards_total=int(data.get("shards_total", 0)),
            shards_ok=int(data.get("shards_ok", 0)),
            partial=bool(data.get("partial", False)),
            elapsed_seconds=float(data.get("elapsed_seconds", 0.0)),
            shards=tuple(
                PhageRagShardStatus(
                    shard=str(item.get("shard", "")),
                    ok=bool(item.get("ok")),
                    elapsed_seconds=(
                        float(item["elapsed_seconds"])
                        if item.get("elapsed_seconds") is not None
                        else None
                    ),
                    status_code=(
                        int(item["status_code"])
                        if item.get("status_code") is not None
                        else None
                    ),
                    error=str(item["error"]) if item.get("error") else None,
                )
                for item in data.get("shards", [])
                if isinstance(item, dict)
            ),
            related_entities=tuple(
                _parse_entity_hit(item)
                for item in data.get("related_entities", [])
                if isinstance(item, dict)
            ),
        )

    async def search_entities(
        self, query: str, *, limit: int = 20
    ) -> PhageRagEntitySearchOutput:
        data = await self._request(
            "GET",
            "/api/entities/search",
            params={"q": query, "limit": limit},
        )
        return PhageRagEntitySearchOutput(
            query=str(data.get("query", query)),
            graph_version=str(data.get("graph_version", "")),
            total=int(data.get("total", 0)),
            items=tuple(
                _parse_entity_hit(item)
                for item in data.get("items", [])
                if isinstance(item, dict)
            ),
        )

    async def query_subgraph(
        self,
        query: str,
        *,
        node_limit: int = 20,
        edge_limit: int = 40,
        max_hops: int = 1,
    ) -> PhageRagSubgraphOutput:
        data = await self._request(
            "GET",
            "/api/query-subgraph",
            params={
                "q": query,
                "node_limit": node_limit,
                "edge_limit": edge_limit,
                "max_hops": max_hops,
            },
        )
        return PhageRagSubgraphOutput(
            query=str(data.get("query", query)),
            graph_version=str(data.get("graph_version", "")),
            focus_entity_id=(
                str(data["focus_entity_id"])
                if data.get("focus_entity_id") is not None
                else None
            ),
            seed_entity_ids=tuple(str(s) for s in data.get("seed_entity_ids", [])),
            nodes=tuple(
                PhageRagSubgraphNode(
                    id=str(item.get("id", "")),
                    source_id=str(item.get("source_id", "")),
                    name=str(item.get("name", "")),
                    entity_type=str(item.get("entity_type", "")),
                    description=str(item.get("description", "")),
                    degree=int(item.get("degree", 0)),
                    rank=int(item.get("rank", 0)),
                    source_shards=tuple(str(s) for s in item.get("source_shards", [])),
                    evidence_count=int(item.get("evidence_count", 0)),
                )
                for item in data.get("nodes", [])
                if isinstance(item, dict)
            ),
            edges=tuple(
                PhageRagSubgraphEdge(
                    edge_key=str(item.get("edge_key", "")),
                    start_id=str(item.get("start_id", "")),
                    end_id=str(item.get("end_id", "")),
                    description=str(item.get("description", "")),
                    occurrence_count=int(item.get("occurrence_count", 0)),
                    evidence_count=int(item.get("evidence_count", 0)),
                    relationship_source_shards=tuple(
                        str(s) for s in item.get("relationship_source_shards", [])
                    ),
                )
                for item in data.get("edges", [])
                if isinstance(item, dict)
            ),
            truncated=bool(data.get("truncated", False)),
            truncation_reasons=tuple(str(r) for r in data.get("truncation_reasons", [])),
        )

    async def get_entity_evidence(
        self, identifier: str, *, limit: int = 10, offset: int = 0
    ) -> PhageRagEvidenceOutput:
        data = await self._request(
            "GET",
            f"/api/entities/{quote(identifier, safe='')}/evidence",
            params={"limit": limit, "offset": offset},
        )
        return PhageRagEvidenceOutput(
            identifier=identifier,
            graph_version=str(data.get("graph_version", "")),
            total=int(data.get("total", 0)),
            items=tuple(
                PhageRagEvidenceItem(
                    chunk_id=str(item.get("chunk_id", "")),
                    document_id=str(item.get("document_id", "")),
                    shard_id=str(item.get("shard_id", "")),
                    file_path=str(item.get("file_path", "")),
                    content=str(item.get("content", "")),
                    status=str(item.get("status", "")),
                )
                for item in data.get("items", [])
                if isinstance(item, dict)
            ),
        )

    async def browse_hierarchy(
        self,
        *,
        parent_id: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> PhageRagHierarchyOutput:
        path = (
            "/api/hierarchy"
            if parent_id is None
            else f"/api/hierarchy/{quote(parent_id, safe='')}/children"
        )
        params: dict[str, Any] = {"limit": limit}
        if cursor is not None:
            params["cursor"] = cursor
        data = await self._request("GET", path, params=params)
        return PhageRagHierarchyOutput(
            graph_version=str(data.get("graph_version", "")),
            hierarchy_version=str(data.get("hierarchy_version", "")),
            total=int(data.get("total", 0)),
            next_cursor=str(data["next_cursor"]) if data.get("next_cursor") else None,
            breadcrumb=tuple(
                _parse_hierarchy_item(item)
                for item in data.get("breadcrumb", [])
                if isinstance(item, dict)
            ),
            items=tuple(
                _parse_hierarchy_item(item)
                for item in data.get("items", [])
                if isinstance(item, dict)
            ),
            edges=tuple(
                PhageRagHierarchyEdge(
                    source_id=str(item.get("source_id", "")),
                    target_id=str(item.get("target_id", "")),
                    edge_count=int(item.get("edge_count", 1)),
                )
                for item in data.get("edges", [])
                if isinstance(item, dict)
            ),
        )

    async def graph_topology(self) -> PhageRagTopologyOutput:
        data = await self._request("GET", "/api/graph/topology")
        return PhageRagTopologyOutput(
            graph_version=str(data.get("graph_version", "")),
            analysis_version=str(data.get("analysis_version", "")),
            nodes=int(data.get("nodes", 0)),
            edges=int(data.get("edges", 0)),
            isolated_nodes=int(data.get("isolated_nodes", 0)),
            degree_one_nodes=int(data.get("degree_one_nodes", 0)),
            avg_degree=float(data.get("avg_degree", 0.0)),
            median_degree=float(data.get("median_degree", 0.0)),
            p90_degree=int(data.get("p90_degree", 0)),
            p95_degree=int(data.get("p95_degree", 0)),
            max_degree=int(data.get("max_degree", 0)),
            density=float(data.get("density", 0.0)),
            component_count=int(data.get("component_count", 0)),
            largest_component_nodes=int(data.get("largest_component_nodes", 0)),
            largest_component_ratio=float(data.get("largest_component_ratio", 0.0)),
            max_core_number=int(data.get("max_core_number", 0)),
            community_count=int(data.get("community_count", 0)),
            shard_count=int(data.get("shard_count", 0)),
            degree_buckets=tuple(
                PhageRagDegreeBucket(
                    label=str(item.get("label", "")),
                    min_degree=int(item.get("min_degree", 0)),
                    max_degree=(
                        int(item["max_degree"]) if item.get("max_degree") is not None else None
                    ),
                    node_count=int(item.get("node_count", 0)),
                    ratio=float(item.get("ratio", 0.0)),
                )
                for item in data.get("degree_buckets", [])
                if isinstance(item, dict)
            ),
            shard_stats=tuple(
                PhageRagShardStat(
                    shard_id=str(item.get("shard_id", "")),
                    nodes=int(item.get("nodes", 0)),
                    edges=int(item.get("edges", 0)),
                )
                for item in data.get("shard_stats", [])
                if isinstance(item, dict)
            ),
        )

    async def get_document(
        self,
        *,
        document_id: str | None = None,
        file_path: str | None = None,
        shard_id: str | None = None,
        max_chars: int = 24_000,
    ) -> PhageRagDocumentOutput:
        params: dict[str, Any] = {}
        if document_id and document_id.strip():
            params["document_id"] = document_id.strip()
        if file_path and file_path.strip():
            path = file_path.strip()
            if path.startswith("/") or "\\" in path or ":" in path or ".." in path.split("/"):
                raise DomainError(ErrorCode.VALIDATION_ERROR, "Use a relative corpus reference.")
            params["file_path"] = path
        if shard_id and shard_id.strip():
            params["shard_id"] = shard_id.strip()
        if "document_id" not in params and "file_path" not in params:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                "At least one of document_id or file_path is required.",
            )
        data = await self._request("GET", "/api/documents/lookup", params=params)
        full_md = str(data.get("content_markdown", ""))
        truncated = len(full_md) > max_chars
        return PhageRagDocumentOutput(
            document_id=str(data.get("document_id", "")),
            file_path=str(data.get("file_path", "")),
            shard_id=str(data.get("shard_id", "")),
            title=str(data.get("title", "")),
            chunk_count=int(data.get("chunk_count", 0)),
            content_markdown=full_md[:max_chars] if truncated else full_md,
            truncated=truncated,
            graph_version=str(data.get("graph_version", "")),
        )


def _parse_entity_hit(item: dict[str, Any]) -> PhageRagEntityHit:
    return PhageRagEntityHit(
        id=str(item.get("id", "")),
        source_id=str(item.get("source_id", "")),
        name=str(item.get("name", "")),
        entity_type=str(item.get("entity_type", "")),
        description=str(item.get("description", "")),
        degree=int(item.get("degree", 0)),
        source_shards=tuple(str(s) for s in item.get("source_shards", [])),
        evidence_count=int(item.get("evidence_count", 0)),
        score=float(item.get("score", 0.0)),
        match_reason=str(item.get("match_reason", "")),
    )


def _parse_hierarchy_item(item: dict[str, Any]) -> PhageRagHierarchyItem:
    raw_kind = str(item.get("kind", "community"))
    kind: Literal["component", "community", "entity"]
    if raw_kind == "component":
        kind = "component"
    elif raw_kind == "entity":
        kind = "entity"
    else:
        kind = "community"
    return PhageRagHierarchyItem(
        id=str(item.get("id", "")),
        parent_id=str(item["parent_id"]) if item.get("parent_id") is not None else None,
        level=int(item.get("level", 0)),
        kind=kind,
        member_count=int(item.get("member_count", 1)),
        name=str(item["name"]) if item.get("name") is not None else None,
        entity_type=str(item["entity_type"]) if item.get("entity_type") is not None else None,
    )
