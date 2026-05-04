# MCP Swagger API Explorer (Python)

A local MCP server that reads a remote Swagger/OpenAPI spec and gives Claude a complete picture of every endpoint — what it accepts, what it returns — without making any live HTTP calls.

---

## Project Structure

```
mcp-swagger/
├── server.py          # MCP server (FastMCP)
├── requirements.txt   # Python dependencies
├── .env.example       # Sample env vars (copy to .env)
├── .mcp.json          # MCP client config (Claude Code / project-local)
└── mcp.md             # This file
```

---

## 1. Prerequisites

- Python **3.10+** (3.12 recommended)
- `pip` available on your `PATH`
- A reachable Swagger / OpenAPI URL (JSON or YAML)

---

## 2. Setup

### Clone and create a virtual environment

```bash
git clone <this-repo> mcp-swagger
cd mcp-swagger

python3 -m venv .venv
source .venv/bin/activate            # macOS / Linux
# .venv\Scripts\activate              # Windows PowerShell
```

### Install dependencies

```bash
pip install -r requirements.txt
```

### Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

| Variable      | Required | Description                                  |
| ------------- | -------- | -------------------------------------------- |
| `SWAGGER_URL` | yes      | URL of the Swagger/OpenAPI JSON or YAML spec |

### Smoke-test the server

```bash
python server.py
```

It should start without errors. Stop it with `Ctrl+C` once you see it running — the MCP client will launch it on demand.

---

## 3. Register the MCP Server

Pick whichever client you use.

### Option A — Claude Code (project-local, recommended)

The repo already contains a `.mcp.json` at the project root:

```json
{
  "mcpServers": {
    "swagger-api-explorer": {
      "command": "/absolute/path/to/mcp-swagger/.venv/bin/python",
      "args": ["/absolute/path/to/mcp-swagger/server.py"],
      "env": {
        "SWAGGER_URL": "https://api.example.com/swagger.json"
      }
    }
  }
}
```

Update both absolute paths to match your machine, then run `claude` from this directory. Claude Code will pick up `.mcp.json` automatically.

> Tip: pointing `command` at `.venv/bin/python` ensures the MCP server uses the venv's installed dependencies.

### Option B — Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows):

```json
{
  "mcpServers": {
    "swagger-api-explorer": {
      "command": "/absolute/path/to/mcp-swagger/.venv/bin/python",
      "args": ["/absolute/path/to/mcp-swagger/server.py"],
      "env": {
        "SWAGGER_URL": "https://api.example.com/swagger.json"
      }
    }
  }
}
```

Then **fully quit and restart Claude Desktop**.

---

## 4. Verify it's connected

- **Claude Code**: run `/mcp` — `swagger-api-explorer` should be listed as `connected`.
- **Claude Desktop**: open a new chat and look for the tools icon; the five tools below should appear.

---

## 5. Available Tools

| Tool                  | Description                                                              |
| --------------------- | ------------------------------------------------------------------------ |
| `list_endpoints`      | Lists all API endpoints with HTTP methods and summaries                  |
| `search_endpoints`    | Searches endpoints by keyword (path, summary, description, tags)         |
| `get_endpoint_schema` | Returns the fully-resolved schema for an endpoint — all `$ref`s expanded |
| `get_request_example` | Generates a concrete example request body + parameter breakdown          |
| `get_response_schema` | Returns the fully-resolved response schema for a given status code       |

---

## 6. Example Prompts

| Prompt                                                    | Tool triggered        |
| --------------------------------------------------------- | --------------------- |
| _"List all endpoints"_                                    | `list_endpoints`      |
| _"Find all endpoints related to documents"_               | `search_endpoints`    |
| _"Show me the full schema for POST /upload"_              | `get_endpoint_schema` |
| _"What payload does POST /documents/upload expect?"_      | `get_request_example` |
| _"What does the 200 response from GET /users look like?"_ | `get_response_schema` |
| _"What fields are required to call POST /ingest?"_        | `get_request_example` |

---

## 7. How `$ref` Resolution Works

OpenAPI specs use `$ref` pointers like `{"$ref": "#/components/schemas/UploadRequest"}`.
Without resolution, Claude only sees the pointer — not the actual fields.

This server recursively expands every `$ref` before returning data, so Claude sees:

```json
{
  "type": "object",
  "properties": {
    "file_name": { "type": "string" },
    "content_type": {
      "type": "string",
      "enum": ["application/pdf", "text/plain"]
    },
    "metadata": {
      "type": "object",
      "properties": {
        "source": { "type": "string" },
        "tags": { "type": "array", "items": { "type": "string" } }
      }
    }
  },
  "required": ["file_name", "content_type"]
}
```

Circular references are detected and replaced with a `(circular ref: ...)` placeholder.

---

## 8. Troubleshooting

| Symptom                                 | Fix                                                                                             |
| --------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Server starts but Claude shows no tools | Restart the client; verify the absolute path in `.mcp.json` / `claude_desktop_config.json`      |
| `ModuleNotFoundError: mcp`              | Activate the venv and re-run `pip install -r requirements.txt`; ensure `command` points to venv |
| HTTP error fetching spec                | Test `curl $SWAGGER_URL` — confirm the URL is reachable and returns valid JSON/YAML             |
| YAML spec not parsed                    | URL must end in `.yaml` or `.yml` for YAML detection                                            |

---

## Tips

- **YAML specs**: Supported automatically if the URL ends in `.yaml` or `.yml`.
- **Swagger 2.x & OpenAPI 3.x**: Both formats supported.
- **Test locally**: Run `python server.py` directly before connecting to Claude to catch errors early.
