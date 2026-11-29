"""Inspection and traversal use the same immutable eligibility as search."""

from uuid import UUID

from domain_kg.engine.scope import EligibilityResolver
from domain_kg.errors import DomainError, ErrorCode, inaccessible_reference
from domain_kg.graph.exploration import (
    compact_entity,
    matching_entities,
    topology,
    visible_entity_ids,
)
from domain_kg.graph.repository import GraphData, GraphRepository
from domain_kg.graph.views import (
    EntityEvidenceItem,
    EntityEvidencePage,
    EntityMatches,
    GraphTopology,
    NodeView,
    SubgraphView,
)
from domain_kg.graph.visibility_models import NodeFence
from domain_kg.identity.models import AccessContext
from domain_kg.jobs.queue import JobQueue
from domain_kg.retrieval.models import SearchFilters, SearchRequest, SubgraphRequest
from domain_kg.revisions.journal import PublicationJournal
from domain_kg.revisions.models import PublishedView, RetainedSelection


class AcceptedMetadata:
    """Branch verification follows eligibility, so private payloads are never read."""

    def __init__(self, queue: JobQueue) -> None:
        self.journal = PublicationJournal(queue)

    async def node_fences(
        self, access: AccessContext, kg_id: UUID, materials: tuple[UUID, ...]
    ) -> tuple[NodeFence, ...]:
        from domain_kg.graph.node_actions import NodeVisibilityService

        return await NodeVisibilityService(self.journal.queue).load(access, kg_id, materials)

    async def load(self, access: AccessContext, kg_id: UUID) -> PublishedView:
        return await self.journal.load_metadata(access, kg_id)

    async def retained(
        self, access: AccessContext, kg_id: UUID, material_id: UUID, version_id: UUID
    ) -> RetainedSelection:
        return await self.journal.retained(access, kg_id, material_id, version_id)


class GraphService:
    def __init__(self, queue: JobQueue) -> None:
        self.resolver = EligibilityResolver(queue.policy, AcceptedMetadata(queue))
        self.repository = GraphRepository(queue, self.resolver)

    async def overview(
        self, access: AccessContext, kg_id: UUID, filters: SearchFilters, *, page_index: int = 0
    ) -> tuple[SubgraphView, int]:
        if not 0 <= page_index <= 999:
            raise DomainError(ErrorCode.VALIDATION_ERROR, "Invalid graph page.")
        scope = await self.resolver.resolve(
            access,
            SearchRequest(kg_ids=(kg_id,), query="graph", mode="graph", filters=filters),
            kg_id,
        )
        data = await self.repository.open(scope)
        visible = sorted(visible_entity_ids(data), key=str)
        selected = visible[page_index * 200 : (page_index + 1) * 200]
        if not selected:
            await self.resolver.revalidate(scope)
            return SubgraphView(
                kg_id=kg_id, revision=scope.current_view.revision, nodes=(), edges=()
            ), len(visible)
        view = await self.repository.traverse(
            scope,
            SubgraphRequest(
                kg_id=kg_id,
                seed_ids=tuple(selected),
                max_hops=1,
                max_nodes=200,
                max_edges=400,
                filters=filters,
            ),
            data=data,
        )
        await self.resolver.revalidate(scope)
        return view.model_copy(update={"truncation": view.truncation or len(visible) > 200}), len(
            visible
        )

    async def get_node(
        self,
        access: AccessContext,
        kg_id: UUID,
        entity_id: UUID,
        filters: SearchFilters | None = None,
    ) -> NodeView:
        request = SearchRequest(
            kg_ids=(kg_id,), query=str(entity_id), mode="graph", filters=filters or SearchFilters()
        )
        scope = await self.resolver.resolve(access, request, kg_id)
        node = self.repository.node(await self.repository.open(scope), entity_id)
        await self.resolver.revalidate(scope)
        if node is None:
            raise inaccessible_reference()
        return node

    async def _visible_graph(
        self, access: AccessContext, kg_id: UUID, filters: SearchFilters
    ) -> GraphData:
        scope = await self.resolver.resolve(
            access, SearchRequest(kg_ids=(kg_id,), query="graph", filters=filters), kg_id
        )
        return await self.repository.open(scope)

    async def search_entities(
        self, access: AccessContext, kg_id: UUID, query: str, filters: SearchFilters, *, limit: int
    ) -> EntityMatches:
        if not query.strip() or len(query) > 300 or not 1 <= limit <= 50:
            raise DomainError(ErrorCode.VALIDATION_ERROR, "Invalid entity search.")
        data = await self._visible_graph(access, kg_id, filters)
        results = tuple(
            compact_entity(node)
            for identifier in matching_entities(data, query)[:limit]
            if (node := self.repository.node(data, identifier)) is not None
        )
        await self.resolver.revalidate(data.scope)
        return EntityMatches(kg_id=kg_id, revision=data.scope.current_view.revision, items=results)

    async def entity_evidence(
        self,
        access: AccessContext,
        kg_id: UUID,
        entity_id: UUID,
        filters: SearchFilters,
        *,
        offset: int,
        limit: int,
    ) -> EntityEvidencePage:
        from domain_kg.imports.evidence import source_origin
        from domain_kg.retrieval.graph import source_citation

        if not 0 <= offset <= 20_000 or not 1 <= limit <= 25:
            raise DomainError(ErrorCode.VALIDATION_ERROR, "Invalid evidence page.")
        data = await self._visible_graph(access, kg_id, filters)
        node = self.repository.node(data, entity_id)
        if node is None:
            raise inaccessible_reference()
        rows = sorted(
            (
                item for item in data.observations
                if data.entity_id(item.entity.id, item.material_id) == node.id
            ),
            key=lambda item: str(item.id),
        )
        items = tuple(
            EntityEvidenceItem(
                id=item.id,
                citation_id=source_citation(
                    item.org_id, kg_id, item.material_id, item.version_id, item.chunk_id
                ),
                material_id=item.material_id,
                version_id=item.version_id,
                spans=item.spans,
                import_origin=source_origin(data.scope, item),
            )
            for item in rows[offset : offset + limit]
        )
        await self.resolver.revalidate(data.scope)
        return EntityEvidencePage(
            kg_id=kg_id,
            entity_id=node.id,
            revision=data.scope.current_view.revision,
            items=items,
            next_offset=offset + limit if offset + limit < len(rows) else None,
        )

    async def topology(
        self, access: AccessContext, kg_id: UUID, filters: SearchFilters, *, offset: int, limit: int
    ) -> GraphTopology:
        if not 0 <= offset <= 20_000 or not 1 <= limit <= 25:
            raise DomainError(ErrorCode.VALIDATION_ERROR, "Invalid related topics page.")
        data = await self._visible_graph(access, kg_id, filters)
        result = topology(data, self.repository, offset=offset, limit=limit)
        await self.resolver.revalidate(data.scope)
        return result

    async def subgraph(self, access: AccessContext, request: SubgraphRequest) -> SubgraphView:
        request = SubgraphRequest.model_validate(request)
        scope = await self.resolver.resolve(
            access,
            SearchRequest(
                kg_ids=(request.kg_id,),
                query="graph",
                mode="graph",
                filters=request.filters,
                max_hops=request.max_hops,
                max_nodes=request.max_nodes,
                max_edges=request.max_edges,
            ),
            request.kg_id,
        )
        return await self.repository.traverse(scope, request)
