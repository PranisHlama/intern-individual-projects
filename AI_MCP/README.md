# AI Chat Assistant for Odoo

An AI assistant for Odoo 20, built from two cooperating components: the **`ai_chat` Odoo addon** and a **Node.js/TypeScript harness**. The addon provides the Odoo chat interface and exposes user-authorized ERP information through MCP tools. The harness connects the interface to configured language models, manages conversations and invokes those tools when needed.

The project is intended to let Odoo users ask natural-language questions about supported ERP data and company knowledge from the Odoo backend.

## Components

| Component | Location | Responsibility |
|---|---|---|
| Odoo addon | [`ai_chat/`](ai_chat/) | OWL chat panel, Odoo-to-harness proxy routes, MCP endpoint, Odoo-backed tools and tool permission mappings. |
| Harness | [`harness/`](harness/) | Authenticated HTTP API, model selection, LLM requests, MCP client, conversation and model-preference storage. |

## Key Features

### Odoo addon

- **Chat panel:** Odoo backend systray interface for messaging, viewing the current conversation, starting a new conversation, selecting a configured model and rendering basic Markdown.
- **MCP server:** JSON-RPC endpoint at `/ai_chat/mcp` for initialization, ping, tool discovery and tool execution.
- **Manufacturing:** List and filter manufacturing orders, or retrieve order details including related BOM lines, work orders, stock moves and scrap records.
- **Bills of Materials:** List BOMs with supported filters or retrieve BOM components, operations and by-products.
- **Inventory:** Query stock quantities by product and location, or retrieve product-level on-hand, forecast, incoming, outgoing and free quantities.
- **Knowledge search:** Search Markdown documents in the configured knowledge directory using a local term-based ranking implementation.
- **Access controls:** MCP tool visibility and calls use configured Odoo group permissions; tool handlers execute within the identified Odoo user's environment.

Registered tools: `ping`, `search_knowledge`, `get_manufacturing_orders`, `get_manufacturing_order`, `get_boms`, `get_bom`, `get_stock_levels` and `get_product_stock`.

### Harness

- **HTTP API:** Chat, current conversation history, new conversation, model listing and model preference endpoints.
- **Model registry:** Reads provider and model configuration from `MODELS_CONFIG`. The current adapters implement NVIDIA and Gemini clients.
- **MCP integration:** Discovers user-visible tools and sends tool calls to the Odoo addon.
- **Conversation context:** Redis-backed conversation storage with configured TTL and model-aware context-window handling; an in-memory conversation store adapter is also present.
- **Authentication and logging:** Odoo proxy requests use API-key and Odoo-user headers; request correlation and structured logging are provided by the harness.

## How It Works

1. The user sends a message from the Odoo chat panel.
2. The Odoo controller forwards the request and Odoo user ID to the harness.
3. The harness authenticates the request, resolves the selected model, loads conversation context and provides permitted MCP tools to the model.
4. If the model requests a tool, the harness calls the Odoo MCP endpoint. Odoo checks its shared internal key, establishes the user's environment, checks tool permissions and queries records using the Odoo ORM (or searches Markdown knowledge files).
5. The harness passes tool results back to the model and returns the assistant reply to Odoo for display.

```mermaid
sequenceDiagram
    actor User
    participant UI as Odoo chat panel
    participant Proxy as Odoo proxy controller
    participant Harness
    participant LLM as Configured language model
    participant MCP as Odoo MCP endpoint
    participant ORM as Odoo ORM / knowledge files

    User->>UI: Send message
    UI->>Proxy: JSON-RPC request
    Proxy->>Harness: Authenticated chat request + user ID
    Harness->>LLM: Message, context and permitted tools
    opt A tool is requested
        LLM-->>Harness: Tool call
        Harness->>MCP: JSON-RPC tools/call
        MCP->>ORM: Query as Odoo user
        ORM-->>MCP: Result
        MCP-->>Harness: Tool result
        Harness->>LLM: Continue with tool result
    end
    LLM-->>Harness: Assistant response
    Harness-->>Proxy: Chat response
    Proxy-->>UI: JSON-RPC response
    UI-->>User: Display response
```

## Technology Stack

| Area | Technologies |
|---|---|
| ERP addon | Odoo 20, Python, Odoo ORM, XML, OWL, JavaScript |
| Orchestrator | Node.js 20+, TypeScript, Express |
| Model clients | NVIDIA and Gemini adapters, configured through `MODELS_CONFIG` |
| Tool protocol | JSON-RPC 2.0 and MCP |
| Conversation storage | Redis; an in-memory conversation store adapter is also included |
| Odoo dependencies | `web`, `mrp` and `stock` |
| Harness tests | Vitest unit and contract test suites |
| Addon tests | Odoo transaction tests for manufacturing-order and BOM tools |

## Project Structure

```text
.
├── ai_chat/                    # Odoo addon (symlink to the addon source repository)
│   ├── controllers/             # Odoo proxy and MCP HTTP endpoints
│   ├── mcp/tools/               # Manufacturing, BOM, inventory, knowledge, system tools
│   ├── models/                  # Tool permission mapping
│   ├── security/                # Groups and access rules
│   ├── static/src/              # OWL chat UI, template and styles
│   ├── tests/                   # Odoo integration tests
│   └── __manifest__.py
├── harness/
│   ├── src/application/         # Chat, conversation and model use cases
│   ├── src/domain/              # Entities, ports and domain services
│   ├── src/infrastructure/      # HTTP, LLM, MCP, storage and configuration adapters
│   ├── src/container/           # Dependency injection and application entry point
│   └── tests/                   # Unit and contract tests
├── docs/                        # Setup and configuration guides
```

## Requirements

- **Odoo 20** with the `web`, `mrp` and `stock` modules installed.
- **Node.js 20 or later** and **pnpm** for the harness.
- **Redis 7 or later** for the configured harness storage.
- A configured, reachable language-model provider and model.
- Network connectivity between Odoo, the harness, Redis and the selected model API as applicable.

## Configuration and Setup

For step-by-step setup, environment variables, network guidance, updating, and troubleshooting, see the [Configuration and Setup Guide](docs/configuration.md). It covers both the Odoo addon and harness.

## API and MCP Endpoints

The harness HTTP API is consumed by the Odoo proxy. All `/v1` routes require the API key and Odoo-user headers.

| Method | Harness path | Purpose |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/v1/chat` | Submit a chat message |
| `GET` | `/v1/chat/current` | Read the current user's conversation |
| `DELETE` | `/v1/chat/current` | Start a new conversation by deleting current history |
| `GET` | `/v1/models` | List configured models |
| `GET` | `/v1/model/preference` | Read current user's model preference |
| `POST` | `/v1/model/preference` | Set current user's model preference |

The Odoo MCP endpoint is `POST /ai_chat/mcp`. The harness uses it for MCP initialization, tool discovery and tool execution. It requires `X-MCP-Internal-Key` and `X-Odoo-User-Id` headers; the addon forwards the protocol version header as well.

## Project Status

The Odoo addon currently provides the chat panel, proxy routes, MCP endpoint, permission mappings and eight registered tools. The harness provides an authenticated HTTP API, model registry with NVIDIA and Gemini clients, MCP tool execution, Redis-backed conversation and preference storage and model selection. Unit/contract tests exist for the harness; Odoo transaction tests cover manufacturing and BOM MCP tools and require a configured Odoo test database.

Sales-order specifications are present, but sales-order MCP tools are not registered. The current MCP tool set is query-oriented and does not include record-creation or modification tools. Streaming capability is represented in model configuration, but the chat endpoint currently returns a regular JSON response rather than streaming tokens.

