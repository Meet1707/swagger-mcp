import httpx
import yaml
import json
import os
from mcp.server.fastmcp import FastMCP

SWAGGER_URL = os.getenv("SWAGGER_URL", "https://api.example.com/swagger.json")

mcp = FastMCP("swagger-api-explorer")


def fetch_spec() -> dict:
    response = httpx.get(SWAGGER_URL, timeout=15)
    response.raise_for_status()
    if SWAGGER_URL.endswith((".yaml", ".yml")):
        return yaml.safe_load(response.text)
    return response.json()


def resolve_ref(ref: str, spec: dict) -> dict:
    """Resolve a $ref pointer like '#/components/schemas/Foo' against the spec."""
    if not ref.startswith("#/"):
        return {"$ref": ref}  # external ref — return as-is
    parts = ref.lstrip("#/").split("/")
    node = spec
    for part in parts:
        node = node.get(part, {})
    return node


def resolve_schema(schema: dict, spec: dict, _visited: set = None) -> dict:
    """Recursively resolve all $ref pointers within a schema."""
    if _visited is None:
        _visited = set()

    if not isinstance(schema, dict):
        return schema

    if "$ref" in schema:
        ref = schema["$ref"]
        if ref in _visited:
            return {"description": f"(circular ref: {ref})"}
        _visited = _visited | {ref}
        resolved = resolve_ref(ref, spec)
        return resolve_schema(resolved, spec, _visited)

    result = {}
    for key, value in schema.items():
        if isinstance(value, dict):
            result[key] = resolve_schema(value, spec, _visited)
        elif isinstance(value, list):
            result[key] = [
                resolve_schema(item, spec, _visited) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            result[key] = value
    return result


def build_example(schema: dict, spec: dict, _depth: int = 0) -> object:
    """Build a concrete example value from a JSON Schema definition."""
    if _depth > 6:
        return "..."

    if not isinstance(schema, dict):
        return None

    if "$ref" in schema:
        resolved = resolve_ref(schema["$ref"], spec)
        return build_example(resolved, spec, _depth)

    # Use provided example first
    if "example" in schema:
        return schema["example"]

    schema_type = schema.get("type")

    if "enum" in schema:
        return schema["enum"][0]

    if "allOf" in schema:
        merged = {}
        for sub in schema["allOf"]:
            sub_example = build_example(sub, spec, _depth)
            if isinstance(sub_example, dict):
                merged.update(sub_example)
        return merged or None

    if "oneOf" in schema or "anyOf" in schema:
        options = schema.get("oneOf") or schema.get("anyOf")
        return build_example(options[0], spec, _depth)

    if schema_type == "object" or "properties" in schema:
        props = schema.get("properties", {})
        return {
            key: build_example(prop_schema, spec, _depth + 1)
            for key, prop_schema in props.items()
        }

    if schema_type == "array":
        items = schema.get("items", {})
        return [build_example(items, spec, _depth + 1)]

    type_defaults = {
        "string": schema.get("format", "string"),
        "integer": 0,
        "number": 0.0,
        "boolean": True,
        "null": None,
    }
    return type_defaults.get(schema_type, None)


@mcp.tool()
def list_endpoints() -> str:
    """List all available API endpoints with their HTTP methods and summaries."""
    spec = fetch_spec()
    lines = []
    for path, methods in spec.get("paths", {}).items():
        for method, details in methods.items():
            if method.lower() in ("get", "post", "put", "patch", "delete"):
                summary = details.get("summary", details.get("operationId", ""))
                lines.append(f"{method.upper():6}  {path}  — {summary}")
    return "\n".join(lines) if lines else "No endpoints found."


@mcp.tool()
def get_endpoint_schema(path: str, method: str = "get") -> str:
    """
    Return the fully-resolved request and response schema for a specific endpoint.
    All $ref pointers are expanded so you see the actual field names and types.
    Args:
        path: API path, e.g. /users/{id}
        method: HTTP method (get, post, put, patch, delete)
    """
    spec = fetch_spec()
    method = method.lower()
    endpoint = spec.get("paths", {}).get(path, {}).get(method)
    if not endpoint:
        return f"No {method.upper()} endpoint found at {path}"

    resolved = resolve_schema(endpoint, spec)
    return json.dumps(resolved, indent=2)


@mcp.tool()
def get_request_example(path: str, method: str = "post") -> str:
    """
    Generate a concrete example request payload for an endpoint.
    Returns a filled-in JSON body (for POST/PUT/PATCH) and lists any path/query params.
    Args:
        path: API path, e.g. /documents/upload
        method: HTTP method (get, post, put, patch, delete)
    """
    spec = fetch_spec()
    method = method.lower()
    endpoint = spec.get("paths", {}).get(path, {}).get(method)
    if not endpoint:
        return f"No {method.upper()} endpoint found at {path}"

    result = {
        "method": method.upper(),
        "path": path,
    }

    # Path and query parameters
    params = endpoint.get("parameters", [])
    if params:
        param_examples = {}
        for param in params:
            param = resolve_schema(param, spec)
            name = param.get("name", "?")
            schema = param.get("schema", {})
            param_examples[name] = {
                "in": param.get("in"),
                "required": param.get("required", False),
                "example": build_example(schema, spec),
                "description": param.get("description", ""),
            }
        result["parameters"] = param_examples

    # Request body
    request_body = endpoint.get("requestBody", {})
    if request_body:
        content = request_body.get("content", {})
        media_type = next(iter(content), None)
        if media_type:
            body_schema = content[media_type].get("schema", {})
            resolved_body = resolve_schema(body_schema, spec)
            result["content_type"] = media_type
            result["body_schema"] = resolved_body
            result["body_example"] = build_example(body_schema, spec)

    # Swagger 2.x body parameter
    for param in params:
        param = resolve_schema(param, spec)
        if param.get("in") == "body":
            schema = param.get("schema", {})
            resolved_body = resolve_schema(schema, spec)
            result["content_type"] = "application/json"
            result["body_schema"] = resolved_body
            result["body_example"] = build_example(schema, spec)

    return json.dumps(result, indent=2)


@mcp.tool()
def get_response_schema(path: str, method: str = "get", status_code: str = "200") -> str:
    """
    Return the fully-resolved response schema for a specific endpoint and status code.
    Args:
        path: API path, e.g. /users/{id}
        method: HTTP method
        status_code: HTTP status code to inspect, e.g. "200", "201", "400"
    """
    spec = fetch_spec()
    method = method.lower()
    endpoint = spec.get("paths", {}).get(path, {}).get(method)
    if not endpoint:
        return f"No {method.upper()} endpoint found at {path}"

    responses = endpoint.get("responses", {})
    response = responses.get(status_code) or responses.get(int(status_code) if status_code.isdigit() else status_code)
    if not response:
        available = list(responses.keys())
        return f"No response defined for status {status_code}. Available: {available}"

    resolved = resolve_schema(response, spec)

    # Also build an example from the response body schema
    content = resolved.get("content", {})
    media_type = next(iter(content), None)
    example = None
    if media_type:
        body_schema = content[media_type].get("schema", {})
        example = build_example(body_schema, spec)

    # Swagger 2.x schema field directly on response
    if "schema" in resolved:
        example = build_example(resolved["schema"], spec)

    result = {"response_schema": resolved}
    if example is not None:
        result["response_example"] = example

    return json.dumps(result, indent=2)


@mcp.tool()
def search_endpoints(keyword: str) -> str:
    """Search endpoints by keyword in path, summary, description, or tags."""
    spec = fetch_spec()
    keyword = keyword.lower()
    lines = []
    for path, methods in spec.get("paths", {}).items():
        for method, details in methods.items():
            if method.lower() not in ("get", "post", "put", "patch", "delete"):
                continue
            haystack = " ".join([
                path,
                details.get("summary", ""),
                details.get("description", ""),
                " ".join(details.get("tags", [])),
            ]).lower()
            if keyword in haystack:
                lines.append(f"{method.upper():6}  {path}  — {details.get('summary', '')}")
    return "\n".join(lines) if lines else f"No endpoints matching '{keyword}'."


if __name__ == "__main__":
    mcp.run()
