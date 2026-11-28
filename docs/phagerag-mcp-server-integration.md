# PhageRAG MCP Server 服务器内调用文档（`phage-platform` / `ss620b`）

本文档面向部署在 `phage-platform`（`ss620b`）同一台服务器上的其他 Agent / 后端服务，说明如何安全、稳定地通过 **MCP Streamable HTTP** 协议调用 PhageRAG 知识图谱与 8 分片 RAG 服务。

---

## 1. 服务接入地址（Endpoint）

`phagerag-mcp` 仅监听宿主机回环网卡（`127.0.0.1`）和 Docker 网桥网关（`172.20.0.1`），**不暴露公网网卡 `144.214.37.139`**。

| 调用方运行环境 | MCP Endpoint URL | 健康检查 URL |
|---|---|---|
| **宿主机进程**（Host） | `http://127.0.0.1:19682/mcp` | `http://127.0.0.1:19682/health` |
| **Docker 容器**（如 `gagent-app-1`，带 `host.docker.internal:host-gateway`） | `http://host.docker.internal:19682/mcp` | `http://host.docker.internal:19682/health` |
| **Docker 容器**（无 `extra_hosts` 时直接用网桥 IP） | `http://172.20.0.1:19682/mcp` | `http://172.20.0.1:19682/health` |

- **协议类型**：MCP Streamable HTTP（无状态 `stateless_http=True`，JSON 响应 `json_response=True`，无需维护 Session ID）。
- **必需请求头**：
  - `Content-Type: application/json`
  - `Accept: application/json, text/event-stream`
- **鉴权状态**：当前内网模式为无鉴权（`auth: "none"`）。若后续开启 `DOMAIN_KG_PHAGERAG_MCP_TOKEN`，调用方只需在请求头增加 `Authorization: Bearer <TOKEN>`。

---

## 2. 可用工具清单（共 7 个只读工具）

所有工具均为只读（`readOnlyHint: true`, `destructiveHint: false`），输入参数严格校验（`additionalProperties: false`），返回结构同时包含：
- `content[0].text`：面向 LLM 的简洁文本摘要
- `structuredContent`：完整结构化 JSON（推荐程序化 Agent 直接读取）

| 工具名 | 典型耗时 | 作用 | 主要参数 |
|---|---|---|---|
| `domain_kg_phagerag_graph_topology` | ~0.1–0.3s | 获取当前图谱版本、总节点/边数、度分布、连通分量与分片统计 | 无（`{}`） |
| `domain_kg_phagerag_search_entities` | ~0.2–0.5s | 在 130.9 万实体中按关键词检索实体 | `query` (必填), `limit` (1–50, 默认 20) |
| `domain_kg_phagerag_query_subgraph` | ~0.5–1.5s | 围绕查询词提取 1–2 跳有界局部子图（节点 + 关系边） | `query` (必填), `node_limit` (1–50, 默认 20), `edge_limit` (1–100, 默认 40), `max_hops` (1–2, 默认 1) |
| `domain_kg_phagerag_get_entity_evidence` | ~0.2–0.5s | 按实体 ID 或名称分页获取原始论文文本切片证据 | `identifier` (必填), `limit` (1–50, 默认 10), `offset` (默认 0) |
| `domain_kg_phagerag_get_document` | ~0.2–0.8s | 读取命中论文的完整重构 Markdown 全文 | `document_id` 或 `file_path` (至少填一个), `shard_id` (可选), `max_chars` (500–100000, 默认 24000) |
| `domain_kg_phagerag_browse_hierarchy` | ~0.2–0.5s | 按「连通分量 → 社区 → 实体」逐层下钻浏览图谱结构 | `parent_id` (可选), `cursor` (可选), `limit` (1–100, 默认 50) |
| `domain_kg_phagerag_rag_query` | 冷查 ~12–20s / 缓存 ~0.1–0.5s | **8/8 全分片 LightRAG 综合问答**，返回带引用的综合回答、参考文献与关联实体 | `command`: `{ "query": "...", "mode": "mix" \| "hybrid" \| "local" \| "global" \| "naive", "top_k": 5, "max_chunks": 40, "max_references": 60, "include_subgraph_links": true }` |

> **注意**：`domain_kg_phagerag_rag_query` 的参数包在 `command` 对象内；其余 6 个工具参数均为顶层扁平字段。

---

## 3. Agent 框架接入配置示例

### 3.1 通用 MCP Client JSON 配置（Docker 容器内 Agent）
```json
{
  "mcpServers": {
    "phagerag": {
      "type": "http",
      "url": "http://host.docker.internal:19682/mcp"
    }
  }
}
```
*(宿主机进程将 `host.docker.internal` 替换为 `127.0.0.1`。)*

### 3.2 Python 官方 `mcp` SDK 调用示例
```python
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

MCP_URL = "http://host.docker.internal:19682/mcp"  # 宿主机用 http://127.0.0.1:19682/mcp

async def main() -> None:
    async with streamablehttp_client(MCP_URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # 1. 列出工具
            tools = await session.list_tools()
            print("Available tools:", [t.name for t in tools.tools])

            # 2. 实体检索
            res = await session.call_tool(
                "domain_kg_phagerag_search_entities",
                {"query": "CRISPR-Cas", "limit": 5},
            )
            print("Search:", res.structuredContent)

            # 3. 8 分片 RAG 问答（注意嵌套在 command 内）
            rag = await session.call_tool(
                "domain_kg_phagerag_rag_query",
                {
                    "command": {
                        "query": "How do anti-CRISPR proteins inhibit CRISPR-Cas systems?",
                        "mode": "mix",
                    }
                },
            )
            print("RAG answer:", rag.structuredContent["answer"][:300])

asyncio.run(main())
```

### 3.3 轻量级原生 HTTP / JSON-RPC 调用（无需安装 `mcp` SDK）
因为服务端启用了 `stateless_http=True, json_response=True`，任何语言都可以直接发 HTTP POST：

```bash
# 1. 探活
curl -sf http://127.0.0.1:19682/health

# 2. 列出全部工具
curl -sf -X POST http://127.0.0.1:19682/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'

# 3. 调用实体检索
curl -sf -X POST http://127.0.0.1:19682/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/call",
    "params": {
      "name": "domain_kg_phagerag_search_entities",
      "arguments": {"query": "Bacteriophage", "limit": 5}
    }
  }'

# 4. 调用 8 分片 RAG 问答
curl -sf -X POST http://127.0.0.1:19682/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "id": 3,
    "method": "tools/call",
    "params": {
      "name": "domain_kg_phagerag_rag_query",
      "arguments": {
        "command": {
          "query": "How do phages overcome CRISPR-Cas immunity?",
          "mode": "mix"
        }
      }
    }
  }'
```

---

## 4. 错误处理、超时与并发建议

1. **超时设置**：
   - 图谱类工具（`topology` / `search_entities` / `query_subgraph` / `get_entity_evidence` / `get_document` / `browse_hierarchy`）：建议设置客户端超时 **15–30 秒**。
   - `domain_kg_phagerag_rag_query`：8 分片冷查通常耗时 **12–25 秒**，建议客户端超时设置为 **60–120 秒**。
2. **统一错误结构**：
   调用失败时 `result.isError` 为 `true`，`result.structuredContent` 格式固定为：
   ```json
   {
     "code": "BACKEND_UNAVAILABLE | RESOURCE_NOT_ACCESSIBLE | VALIDATION_ERROR",
     "message": "...",
     "retryable": true,
     "request_id": "..."
   }
   ```
   仅当 `retryable: true`（如上游瞬时超时或 503）时建议指数退避重试 1–2 次。
3. **并发与缓存**：
   - 底层 `phagerag-gateway` 当前最大并发度为 **16**，并内置 **300 秒**查询结果缓存（相同 query+mode 命中缓存约 0.1–0.2 秒返回）。
   - 若外部 Agent 存在批量任务，建议对 `rag_query` 控制在 **4–8 并发**以内，避免触发上游 LLM API 限流。
4. **代理环境变量注意**：
   - 如果调用方容器内配置了 `HTTP_PROXY` / `HTTPS_PROXY`，请务必确保 `NO_PROXY` 包含 `127.0.0.1,localhost,host.docker.internal,172.20.0.1`（或客户端设置 `trust_env=False`）。

---

## 5. 推荐多工具串联策略（给 Agent Prompt 参考）

- **快速事实/综述问答**：`rag_query` → 如需核实某篇参考文献细节，用返回的 `file_path` 调用 `get_document`。
- **精准关系/机制分析**：`search_entities` 确认实体 → `query_subgraph` 拉取 1–2 跳关系网 → `get_entity_evidence` 查原始切片 → `get_document` 精读全文。
