# Configuration and Setup Guide

This guide walks through configuring the Odoo addon and the Node.js harness so they can work together. It covers local development and the settings needed for a deployment; it is not a substitute for your organization's Odoo deployment procedures.

## 1. What you need

- Odoo **20.0**, with the `web`, `mrp`, and `stock` modules installed.
- Python dependencies already required by your Odoo installation. The addon uses `requests` for its HTTP proxy; install it in the Odoo environment if it is not already available.
- Node.js **20 or later** and **pnpm** (the harness package specifies pnpm 8.15.0).
- Redis **7 or later** for harness storage.
- An API key and model ID for a supported language-model provider. The current harness providers are NVIDIA and Gemini.
- A network path from the Odoo server to the harness, and from the harness to Redis, the Odoo MCP endpoint, and the model provider.

## 2. Prepare the Odoo addon

The addon is in `ai_chat/`. Make sure that directory is available in an Odoo addons path. In this checkout, `ai_chat` is a symlink to the addon source, so make sure its target is present and readable by the Odoo process.

Install or confirm the addon dependencies in the Odoo database:

- `web`
- `mrp`
- `stock`

Then install **AI Chat** from the Odoo Apps interface (update the Apps list first if the addon is not shown). The module manifest declares these dependencies and adds the chat panel to the Odoo backend assets.

## 3. Configure Redis

Provide a reachable Redis 7 (or later) instance for the harness. For local development, Redis can run directly on the host or in a container; in a deployed environment, use the Redis service provided by your infrastructure. Note the hostname, port, and any required username, password, TLS, or database settings. Enter those values in the harness configuration in the next step.

## 4. Configure the harness

Create a local environment file from the example and install dependencies:

```bash
cd harness
cp .env.example .env
pnpm install
```

Edit `harness/.env`. At minimum, set the two shared values below, model credentials and configuration, and the correct MCP URL for your network:

| Variable | Purpose |
|---|---|
| `MCP_INTERNAL_KEY` | Shared secret used when the harness calls the Odoo MCP endpoint. Must match `AI_CHAT_MCP_KEY` in the Odoo process environment. |
| `MCP_URL` | Full URL to the Odoo MCP endpoint, normally `http://<odoo-host>:8069/ai_chat/mcp`. Use a hostname reachable **from the harness**. |
| `MODELS_CONFIG` | JSON configuration for providers and available models, including provider API keys. |
| `REDIS_HOST`, `REDIS_PORT` | Redis address reachable from the harness; defaults are `localhost` and `6379`. |

`MODELS_CONFIG` must be valid JSON and contain at least one provider and one model. Each provider has an `id`, `baseUrl`, and `apiKey`. The current model registry supports provider IDs `nvidia`, `gemini`, and `google` (the latter two use the Gemini client). Each model must identify a configured provider and include `modelId`, `displayName`, `capabilities` (`streaming`, `tools`, and positive `contextWindow`), positive `maxTokens`, `temperature` from 0 to 2, positive `timeoutMs`, and `isDefault`.

The checked-in example provides a complete JSON shape. Replace its sample model IDs and placeholder API keys with values valid for your provider account. Do not commit real credentials.

Other available settings in `harness/.env.example` cover the HTTP port, logging, conversation TTL and limits, Redis authentication/TLS/retries, and MCP timeouts/cache TTL. The harness uses the defaults shown in that template when optional values are omitted.

### Start the harness for development

From `harness/`:

```bash
pnpm dev
```

The development script loads `.env`, starts the TypeScript server, and watches source files. The default port is `8080`; override it with `PORT` if needed. The `/health` endpoint is behind the same authentication middleware as the other harness routes, so provide both headers when checking it. For example, from the harness host, using a valid positive Odoo user ID:

```bash
curl -H "X-API-Key: <your-MCP_INTERNAL_KEY>" \
     -H "X-User-Id: <valid-Odoo-user-id>" \
     http://localhost:8080/health
```

The response should contain `"status":"ok"`.

> **Production note:** The current package's `start` script points to `dist/adapters/primary/express/main.js`, while the current TypeScript entry source is `src/container/main.ts`. Verify and correct the production build/start entrypoint before relying on `pnpm start` or the supplied Dockerfile for deployment. Production processes must receive their environment variables from the deployment environment; the `start` script does not load `.env`.

## 5. Configure the Odoo process

The addon reads its settings from the environment of the running Odoo process. Copy `ai_chat/.env.example` as a reference, but note that the addon does **not** load a `.env` file itself. Configure these variables through the service manager, container environment, or other method used to launch Odoo:

| Variable | Purpose |
|---|---|
| `AI_CHAT_MCP_KEY` | Shared secret for requests to `/ai_chat/mcp`. It must exactly match harness `MCP_INTERNAL_KEY`. |
| `AI_CHAT_BACKEND_URL` | Base URL of the harness as reachable **from Odoo**, for example `http://harness-host:8080`. Do not append `/v1/chat`; the controller adds API paths. |
| `AI_CHAT_API_KEY` | Key sent by Odoo to the harness as `X-API-Key`. It must match the harness `MCP_INTERNAL_KEY`, which the harness uses to authenticate Odoo proxy requests. |
| `AI_KNOWLEDGE_ROOT` | Optional path containing Markdown knowledge documents. Defaults to `/mnt/ai_chat_knowledge`. If that directory contains a `markdown/` subdirectory, documents are searched there; otherwise Markdown files are read from the configured root. |

The two shared-key connections are:

```text
Odoo AI_CHAT_API_KEY  = Harness MCP_INTERNAL_KEY  # Odoo proxy -> harness API
Odoo AI_CHAT_MCP_KEY  = Harness MCP_INTERNAL_KEY  # harness -> Odoo MCP endpoint
```

Use the same strong, private value for these settings in both services. The Odoo user's numeric ID is forwarded by the Odoo controller; the harness uses it as the user context for MCP requests.

### Network address examples

- If both services run directly on one host, `localhost` may work for service-to-service URLs.
- If Odoo and the harness run in separate containers, `localhost` inside one container refers to that container, not the other service. Use the appropriate container/service DNS name or host address.
- `host.docker.internal` is an example used in the addon template and may not be available in every Linux/container setup. Replace it with an address that Odoo can resolve and reach.
- Set `MCP_URL` from the harness's point of view and `AI_CHAT_BACKEND_URL` from Odoo's point of view; these can require different hostnames.

## 6. Verify the setup

1. Confirm Redis is running and reachable from the harness.
2. Start the harness and request `GET /health` on its configured port with the API-key and user-ID headers shown above. Expect a JSON response with `status: "ok"`.
3. Confirm Odoo can reach the harness base URL and that `AI_CHAT_API_KEY` matches `MCP_INTERNAL_KEY`.
4. Confirm the harness can reach `MCP_URL`, that `AI_CHAT_MCP_KEY` matches `MCP_INTERNAL_KEY`, and that the Odoo user ID is valid.
5. Sign in to Odoo as a user with the required Odoo access and open the **AI** systray chat panel. The model selector is populated from the harness model registry.
6. Send a simple message. For an ERP question, verify that the Odoo user has access to the relevant records and that the corresponding tool is available to that user.

## 7. Updating

### Update the Odoo addon

1. Back up the Odoo database according to your normal update procedure.
2. Deploy the updated `ai_chat` source into an addons path used by Odoo.
3. Restart Odoo if required by your deployment so it loads the updated Python code and assets.
4. Update the Apps list and upgrade **AI Chat** for the target database.
5. Check the Odoo logs and test the chat panel and MCP endpoint with an appropriately authorized user.

### Update the harness

1. Back up or preserve your local `harness/.env`; do not overwrite it with the example file.
2. Deploy the updated harness source.
3. From `harness/`, run `pnpm install` to install the versions in the lockfile.
4. Build and test with `pnpm build` and `pnpm test`.
5. Restart the harness using the process manager and production entrypoint verified for your deployment.

## 8. Troubleshooting

| Symptom | Checks |
|---|---|
| Harness fails during startup with an environment or model configuration error | Check required variables (`MCP_INTERNAL_KEY`, `MODELS_CONFIG`), ensure `MODELS_CONFIG` is valid JSON, and verify every model refers to a configured supported provider. |
| Odoo reports that the AI backend is unavailable | Check Odoo logs, confirm the harness is running, verify `AI_CHAT_BACKEND_URL` from Odoo's network, and ensure the configured port is open. |
| Harness responds with an authentication error | Ensure Odoo `AI_CHAT_API_KEY` exactly matches harness `MCP_INTERNAL_KEY`; verify the request contains the Odoo user's ID. |
| MCP requests fail or tools cannot be listed | Check `MCP_URL` from the harness, confirm the Odoo route is reachable, and ensure harness `MCP_INTERNAL_KEY` matches Odoo `AI_CHAT_MCP_KEY`. Check that the Odoo user ID exists. |
| A user cannot see or run a tool, or receives an access error | Check the user's Odoo group membership, the tool permission mapping, and the user's access rights/record rules for the relevant Odoo models. |
| No models appear in the selector | Check provider credentials, model IDs and provider IDs in `MODELS_CONFIG`; inspect harness logs and request `GET /v1/models` through an authenticated Odoo proxy session. |
| Knowledge search returns no results | Check that `AI_KNOWLEDGE_ROOT` is set in the Odoo process environment, that the directory is readable, and that it contains `.md` files (under `markdown/` if that subdirectory exists). |
| Harness cannot connect to Redis | Check `REDIS_HOST`, `REDIS_PORT`, credentials/TLS settings, and network access from the harness. |
| `pnpm start` or the container exits because an entry file is missing | See the production note above: the package script/Docker entrypoint does not currently align with the TypeScript source entrypoint. Correct and verify the production packaging before deployment. |
