"""Entity discovery and graph statistics over the caller's sealed, visible graph."""

from collections import Counter, defaultdict
from unicodedata import normalize
from uuid import UUID

from domain_kg.graph.repository import GraphData, GraphRepository
from domain_kg.graph.views import EntityMatch, GraphTopology, NodeView, RelatedTopicGroup


def visible_entity_ids(data: GraphData) -> set[UUID]:
    return {data.entity_id(item.entity.id, item.material_id) for item in data.observations} | {
        data.entity_id(item.entity.id, context)
        for item in data.manual_nodes
        for context in data.node_contexts(item)
    }


def compact_entity(node: NodeView) -> EntityMatch:
    return EntityMatch(id=node.id, name=node.name, entity_types=node.entity_types)


def matching_entities(data: GraphData, query: str) -> tuple[UUID, ...]:
    def key(text: str) -> str:
        return normalize("NFKC", text).strip().casefold()

    needle = key(query)
    if not needle:
        return ()
    ranked: dict[UUID, int] = {}

    def include(identifier: UUID, names: tuple[str, ...]) -> None:
        for name in names:
            label = key(name)
            if needle in label:
                score = 0 if label == needle else 1 if label.startswith(needle) else 2
                ranked[identifier] = min(ranked.get(identifier, score), score)

    for item in data.observations:
        include(
            data.entity_id(item.entity.id, item.material_id),
            (data.field(item, "name"), *data.field(item, "aliases"), item.identifier or ""),
        )
    for manual in data.manual_nodes:
        names = (manual.changes.name or "", *(manual.changes.aliases or ()))
        for context in data.node_contexts(manual):
            include(data.entity_id(manual.entity.id, context), names)
    return tuple(sorted(ranked, key=lambda candidate: (ranked[candidate], str(candidate))))


def connections(data: GraphData) -> dict[UUID, set[UUID]]:
    neighbors: dict[UUID, set[UUID]] = defaultdict(set)
    for identifier in visible_entity_ids(data):
        neighbors[identifier]
    for support in data.supports:
        ends = data.endpoints(support)
        if len(ends) != 2:
            continue
        left, right = ends
        if support.manual_relation or (left in neighbors and right in neighbors):
            neighbors[left]
            neighbors[right]
            if left != right:
                neighbors[left].add(right)
                neighbors[right].add(left)
    return dict(neighbors)


def components(neighbors: dict[UUID, set[UUID]]) -> list[list[UUID]]:
    visited: set[UUID] = set()
    groups = []
    for first in sorted(neighbors, key=str):
        if first in visited:
            continue
        visited.add(first)
        pending = [first]
        group = []
        while pending:
            identifier = pending.pop()
            group.append(identifier)
            for adjacent in neighbors[identifier] - visited:
                visited.add(adjacent)
                pending.append(adjacent)
        groups.append(group)
    return groups


def topology(
    data: GraphData, repository: GraphRepository, *, offset: int, limit: int
) -> GraphTopology:
    neighbors = connections(data)
    distribution = Counter(len(items) for items in neighbors.values())
    groups = components(neighbors)
    related = sorted((items for items in groups if len(items) > 1), key=len, reverse=True)
    summaries = []
    for group in related[offset : offset + limit]:
        representatives = sorted(group, key=lambda item: (-len(neighbors[item]), str(item)))[:3]
        summaries.append(
            RelatedTopicGroup(
                size=len(group),
                examples=tuple(
                    compact_entity(node)
                    for item in representatives
                    if (node := repository.node(data, item)) is not None
                ),
            )
        )
    return GraphTopology(
        kg_id=data.scope.view.kg_id,
        revision=data.scope.current_view.revision,
        nodes=len(neighbors),
        links=sum(len(items) for items in neighbors.values()) // 2,
        isolated_nodes=distribution[0],
        group_count=len(related),
        neighbor_distribution=dict(sorted(distribution.items())),
        groups=tuple(summaries),
        next_offset=offset + limit if offset + limit < len(related) else None,
    )
