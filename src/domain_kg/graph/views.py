"""Source-qualified graph inspection responses; anchors never supply display fields."""

from uuid import UUID

from domain_kg.graph.curation_models import ManualNode
from domain_kg.graph.identity_models import IdentityWitness
from domain_kg.graph.manual_relations import ManualRelation
from domain_kg.imports.provenance import ImportOrigin
from domain_kg.ingestion.models import Span
from domain_kg.ingestion.resolved import ResolvedEntity
from domain_kg.models import FrozenModel, ManualProvenance, SourceVersion


class NodeView(FrozenModel):
    kg_id: UUID
    id: UUID
    name: str
    aliases: tuple[str, ...]
    descriptions: tuple[str, ...]
    entity_types: tuple[str, ...]
    observations: tuple[ResolvedEntity, ...]
    observation_count: int
    support_count: int
    neighbor_count: int
    truncation: bool = False
    curations: tuple[ManualNode, ...] = ()
    tags: tuple[str, ...] = ()
    identity_members: tuple[UUID, ...] = ()
    identity_mappings: tuple[IdentityWitness, ...] = ()
    requested_id: UUID | None = None
    import_origins: tuple[ImportOrigin, ...] = ()


class EdgeView(FrozenModel):
    subject_id: UUID
    target_id: UUID
    assertion_id: UUID
    support_id: UUID
    predicate: str
    polarity: str
    confidence: float | None
    source: SourceVersion | None
    spans: tuple[Span, ...]
    curation_revision_id: UUID | None = None
    provenance: ManualProvenance | None = None
    status: str = "verified"
    description: str | None = None
    annotations: tuple[ManualRelation, ...] = ()
    tags: tuple[str, ...] = ()
    original_subject_id: UUID | None = None
    original_target_id: UUID | None = None
    identity_mappings: tuple[IdentityWitness, ...] = ()
    import_origin: ImportOrigin | None = None


class SubgraphView(FrozenModel):
    kg_id: UUID
    revision: int
    nodes: tuple[NodeView, ...]
    edges: tuple[EdgeView, ...]
    truncation: bool = False


class EntityMatch(FrozenModel):
    id: UUID
    name: str
    entity_types: tuple[str, ...]


class EntityMatches(FrozenModel):
    kg_id: UUID
    revision: int
    items: tuple[EntityMatch, ...]


class EntityEvidenceItem(FrozenModel):
    id: UUID
    citation_id: UUID
    material_id: UUID
    version_id: UUID
    spans: tuple[Span, ...]
    import_origin: ImportOrigin | None = None


class EntityEvidencePage(FrozenModel):
    kg_id: UUID
    entity_id: UUID
    revision: int
    items: tuple[EntityEvidenceItem, ...]
    next_offset: int | None


class RelatedTopicGroup(FrozenModel):
    size: int
    examples: tuple[EntityMatch, ...]


class GraphTopology(FrozenModel):
    kg_id: UUID
    revision: int
    nodes: int
    links: int
    isolated_nodes: int
    group_count: int
    neighbor_distribution: dict[int, int]
    groups: tuple[RelatedTopicGroup, ...]
    next_offset: int | None
