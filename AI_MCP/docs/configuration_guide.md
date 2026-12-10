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

The harness is configured with environment variables. For local development, put them in `harness/.env`; the dev command loads that file automatically. You only need to edit the Odoo connection, a shared secret, and at least one model/provider to get started.

### Quick start (local development)

From the harness directory:

```bash
cp .env.example .env
pnpm install
# Start the Redis service from docker-compose.yml
docker compose up -d redis
```

Open `.env` and set these values:

| Setting | What to enter |
|---|---|
| `MCP_INTERNAL_KEY` | A long random secret. Use the same value for Odoo's `AI_CHAT_MCP_KEY` and `AI_CHAT_API_KEY`. |
| `MCP_URL` | Odoo MCP endpoint, usually `http://localhost:8069/ai_chat/mcp` when harness and Odoo run directly on the same machine. |
| `MODELS_CONFIG` | A provider API key and at least one model supported by that provider (example below). |

For a minimal NVIDIA configuration, replace the existing `MODELS_CONFIG='...'` value in `.env` with this block. Use a real API key and a model ID enabled for your NVIDIA account:

```dotenv
MODELS_CONFIG='{
  "providers": [
    {
      "id": "nvidia",
      "baseUrl": "https://integrate.api.nvidia.com/v1",
      "apiKey": "YOUR_NVIDIA_API_KEY"
    }
  ],
  "models": [
    {
      "providerId": "nvidia",
      "modelId": "YOUR_NVIDIA_MODEL_ID",
      "displayName": "My NVIDIA model",
      "capabilities": { "streaming": true, "tools": true, "contextWindow": 4096 },
      "maxTokens": 2048,
      "temperature": 0.7,
      "timeoutMs": 45000,
      "isDefault": true
    }
  ]
}'
```

To use Gemini instead, set the provider `id` and model `providerId` to `gemini`, use `https://generativelanguage.googleapis.com/v1beta` as `baseUrl`, and provide a Gemini API key and valid Gemini model ID. You can add more models to the `models` array; set `isDefault` to `true` on the model selected by default. Keep each model's `contextWindow`, `maxTokens`, and `timeoutMs` appropriate for the model/provider.

Start the harness:

```bash
pnpm dev
```

The default HTTP port is `8080` (`PORT` changes it). Check that it started using a valid Odoo user ID and the same shared secret:

```bash
curl -H "X-API-Key: <shared-secret>" \
     -H "X-User-Id: <valid-Odoo-user-id>" \
     http://localhost:8080/health
```

The response should contain `"status":"ok"`. If startup reports invalid configuration, check that the JSON in `MODELS_CONFIG` is valid, that both provider and model are present, and that the model's `providerId` matches a provider `id`.

### Network and optional settings

`MCP_URL` must be reachable **from the harness**. `AI_CHAT_BACKEND_URL` (configured in the Odoo section below) must be reachable **from Odoo**. If they run in separate containers, do not use `localhost` for the other service; use the Compose service name or a reachable host address. The provided `docker-compose.yml` starts Redis only, not the harness or Odoo.

Redis defaults to `localhost:6379`. If the harness itself runs in a container, set `REDIS_HOST` to the Redis service name (for example, `redis`) rather than `localhost`. The remaining options in `.env.example` are optional and have defaults for port, logging, Redis authentication/TLS/retries, conversation retention, and MCP timeouts/cache. Change them only when your deployment needs it.

Do not commit `.env` or real provider/shared-secret credentials. For production, provide configuration through the deployment environment or secret manager rather than relying on a local `.env` file.

> **Production note:** The current package's `start` script points to `dist/adapters/primary/express/main.js`, while the current TypeScript entry source is `src/container/main.ts`. Verify and correct the production build/start entrypoint before relying on `pnpm start` or the supplied Dockerfile for deployment. Production processes must receive their environment variables from the deployment environment; the `start` script does not load `.env`.

## 5. Configure the Odoo process

The addon reads settings from the environment of the running Odoo process using Python's `os.environ.get(...)`. **The addon does not load `.env` files.** Python's `os` module only reads variables already present in the process environment; it does not parse files. Configure these variables through the service manager, container environment (for example, Docker Compose `environment:` or `env_file:`), or other method used to launch Odoo. Restart Odoo after changing its environment.

| Variable | Purpose |
|---|---|
| `AI_CHAT_MCP_KEY` | Shared secret for requests to `/ai_chat/mcp`. It must exactly match harness `MCP_INTERNAL_KEY`. |
| `AI_CHAT_BACKEND_URL` | Base URL of the harness as reachable **from Odoo**, for example `http://harness-host:8080`. Do not append `/v1/chat`; the controller adds API paths. |
| `AI_CHAT_API_KEY` | Key sent by Odoo to the harness as `X-API-Key`. It must match the harness `MCP_INTERNAL_KEY`, which the harness uses to authenticate Odoo proxy requests. |
| `AI_KNOWLEDGE_ROOT` | Optional path containing Markdown knowledge documents. Defaults to `/mnt/ai_chat_knowledge`. If that directory contains a `markdown/` subdirectory, documents are searched there; otherwise Markdown files are read from the configured root. |

For example, configure these in the Odoo service's environment (values shown are placeholders; use a strong secret and your actual network address):

```yaml
services:
  odoo:
    environment:
      AI_CHAT_MCP_KEY: "${MCP_INTERNAL_KEY}"
      AI_CHAT_BACKEND_URL: "http://harness:8080"
      AI_CHAT_API_KEY: "${MCP_INTERNAL_KEY}"
      AI_KNOWLEDGE_ROOT: "/mnt/ai_chat_knowledge"
```


If using Docker Compose `env_file`, provide a file path in the Compose service definition so Compose passes its values into the container. Do not expect a `.env` file placed in the addon directory to be read by Odoo automatically. Protect files containing secrets and do not commit real credentials.

```yaml
services:
  odoo:
    env_file:
      - ./secrets/odoo.env
```

The two shared-key connections are:

```text
Odoo AI_CHAT_API_KEY  = Harness MCP_INTERNAL_KEY  # Odoo proxy -> harness API
Odoo AI_CHAT_MCP_KEY  = Harness MCP_INTERNAL_KEY  # harness -> Odoo MCP endpoint
```

Use the same strong, private value for these settings in both services. The Odoo user's numeric ID is forwarded by the Odoo controller; the harness uses it as the user context for MCP requests.

### Network address examples

- If both services run directly on one host, `localhost` may work for service-to-service URLs.
- If Odoo and the harness run in separate containers, `localhost` inside one container refers to that container, not the other service. Use the appropriate container/service DNS name or host address.
- `host.docker.internal` may be used as a host address in some container setups, but it is not available in every Linux/container setup. Replace it with an address that Odoo can resolve and reach.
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
