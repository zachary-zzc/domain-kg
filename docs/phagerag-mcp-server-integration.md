# Private PhageRAG MCP gateway

The standalone gateway connects to an existing PhageRAG HTTP deployment and
provides a private MCP endpoint for trusted demo clients. It needs neither
Domain KG stores nor a worker.

Set DOMAIN_KG_PHAGERAG_MCP_TOKEN from your secret store before starting
scripts/start_phagerag_mcp.sh. Set DOMAIN_KG_PHAGERAG_API_URL to the approved
upstream service and set DOMAIN_KG_PHAGERAG_READ_TOKEN when that upstream
requires authorization. The launcher binds loopback by default. For an approved
private network deployment, set PHAGERAG_MCP_HOST and DOMAIN_KG_PUBLIC_URL
to the intended endpoint. The transport checks Host and Origin against that
URL. The /healthz endpoint reports gateway mode and authentication status.

Use MCP Streamable HTTP with the gateway Bearer token. Tools are listed under
domain_kg_phagerag_ and cover question answering, entity search, bounded
relationship browsing, source passages, document lookup, groups of related
topics, and graph statistics. Use a corpus document ID or relative reference
from the upstream results for document lookup.
