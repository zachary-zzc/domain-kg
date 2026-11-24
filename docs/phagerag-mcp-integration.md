# PhageRAG Hybrid MCP Integration

Domain KG can mount an existing PhageRAG (`lightrag-graph-platform`) deployment as a read-only external knowledge graph engine on the shared Streamable HTTP `/mcp` server without migrating PhageRAG's 1.33M+ Neo4j entities or 9M+ chunk references into MongoDB/Qdrant.

## Configuration

Set the following environment variables on the Domain KG server:

```dotenv
DOMAIN_KG_PHAGERAG_API_URL=http://127.0.0.1:19681
DOMAIN_KG_PHAGERAG_READ_TOKEN=<optional-lgp-read-token>
DOMAIN_KG_PHAGERAG_TIMEOUT_SECONDS=120
```

When `DOMAIN_KG_PHAGERAG_API_URL` is non-empty, `/mcp` automatically registers six typed, OIDC-authenticated, read-only tools alongside native Domain KG tools:

| MCP Tool | Upstream PhageRAG Endpoint | Capability |
| --- | --- | --- |
| `domain_kg_phagerag_rag_query` | `POST /api/rag/query` | Concurrent 8-shard LightRAG QA with cited references & linked KG entities |
| `domain_kg_phagerag_search_entities` | `GET /api/entities/search` | Bounded Neo4j entity search |
| `domain_kg_phagerag_query_subgraph` | `GET /api/query-subgraph` | Bounded question-driven subgraph (`<=50` nodes, `<=100` edges, `<=2` hops) |
| `domain_kg_phagerag_get_entity_evidence` | `GET /api/entities/{id}/evidence` | Paginated chunk evidence retrieval |
| `domain_kg_phagerag_browse_hierarchy` | `GET /api/hierarchy` & `/children` | Bounded-fanout hierarchy browsing (`Component N · Top Hubs`) |
| `domain_kg_phagerag_graph_topology` | `GET /api/graph/topology` | Global graph counts, degree distribution, and per-shard breakdown |

All six tools enforce Domain KG's standard OIDC/Bearer access verification and fail closed with `UNAUTHENTICATED` when called without a verified token.
