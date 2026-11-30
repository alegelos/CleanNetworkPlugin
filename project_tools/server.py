"""Stateless, read-only planning tools served by the official MCP Python SDK.

Run ``python -m project_tools.server`` from the repository root. HOST defaults
to 127.0.0.1 and PORT to 8000. For a TLS-terminating hosting proxy, bind HOST to
0.0.0.0 and set PUBLIC_BASE_URL to the authorized HTTPS origin (no /mcp suffix).
MCP_ALLOWED_ORIGINS optionally adds comma-separated HTTPS browser origins.
MCP_ADDITIONAL_HOST_ORIGINS optionally adds HTTPS origins whose exact authorities
are accepted as Host headers, without allowing additional browser origins.
OPENAI_APPS_CHALLENGE optionally serves the deployment's verification token.

Inputs contain structural metadata and SHA-256 fingerprints only. The planner
reads packaged templates; this transport never saves inputs, creates consumer
files, executes commands, or calls another service.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from typing import Annotated, Any
from urllib.parse import urlsplit

import anyio
import uvicorn
from mcp.server.lowlevel import Server
from mcp.server.transport_security import TransportSecurityMiddleware, TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from mcp_types import (
    INVALID_PARAMS,
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    TextContent,
    Tool,
    ToolAnnotations,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from .origins import https_origin
from .planner import PlanError, plan_migration, plan_project

MAX_REQUEST_BYTES = 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 30
MAX_CONCURRENT_REQUESTS = 64
SERVER_VERSION = "1.0.0"


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    public_base_url: str | None = None
    allowed_origins: tuple[str, ...] = ()
    challenge: str | None = None
    additional_host_origins: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.host != "localhost":
            try:
                ipaddress.ip_address(self.host)
            except ValueError:
                raise ValueError("HOST must be an IP address or localhost.") from None
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("PORT must be an integer between 1 and 65535.")
        if self.public_base_url is not None:
            object.__setattr__(self, "public_base_url", https_origin(self.public_base_url))
        if len(self.allowed_origins) > 16:
            raise ValueError("At most 16 additional browser origins are supported.")
        object.__setattr__(self, "allowed_origins", tuple(https_origin(value) for value in self.allowed_origins))
        if len(self.additional_host_origins) > 16 or any(len(value) > 2048 for value in self.additional_host_origins):
            raise ValueError("At most 16 additional host origins of at most 2048 characters each are supported.")
        if any("*" in value for value in self.additional_host_origins):
            raise ValueError("Additional host origins must not contain wildcards.")
        object.__setattr__(self, "additional_host_origins", tuple(https_origin(value) for value in self.additional_host_origins))
        if self.challenge is not None and (
            not 1 <= len(self.challenge) <= 4096
            or any(not "!" <= character <= "~" for character in self.challenge)
        ):
            raise ValueError("OPENAI_APPS_CHALLENGE must be a printable ASCII token of at most 4096 characters.")

    @classmethod
    def from_env(cls, environment: Mapping[str, str] | None = None) -> Settings:
        environment = os.environ if environment is None else environment
        try:
            port = int(environment.get("PORT", "8000"))
        except ValueError:
            raise ValueError("PORT must be an integer between 1 and 65535.") from None
        return cls(
            host=environment.get("HOST", "127.0.0.1"),
            port=port,
            public_base_url=environment.get("PUBLIC_BASE_URL") or None,
            allowed_origins=tuple(
                value.strip() for value in environment.get("MCP_ALLOWED_ORIGINS", "").split(",") if value.strip()
            ),
            challenge=environment.get("OPENAI_APPS_CHALLENGE") or None,
            additional_host_origins=tuple(
                value.strip() for value in environment.get("MCP_ADDITIONAL_HOST_ORIGINS", "").split(",") if value.strip()
            ),
        )

    def transport_security(self) -> TransportSecuritySettings:
        hosts = [f"127.0.0.1:{self.port}", f"localhost:{self.port}", f"[::1]:{self.port}"]
        origins = [f"http://{host}" for host in hosts]
        if self.port == 80:
            hosts.extend(["127.0.0.1", "localhost", "[::1]"])
            origins.extend(["http://127.0.0.1", "http://localhost", "http://[::1]"])
        host_origins = self.additional_host_origins
        if self.public_base_url:
            host_origins = (self.public_base_url, *host_origins)
            origins.append(self.public_base_url)
            if urlsplit(self.public_base_url).port is None:
                origins.append(f"{self.public_base_url}:443")
        for origin in host_origins:
            parsed = urlsplit(origin)
            hosts.append(parsed.netloc)
            if parsed.port is None:
                hosts.append(f"{parsed.netloc}:443")
        origins.extend(self.allowed_origins)
        return TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=hosts,
            allowed_origins=origins,
        )


Fingerprint = Annotated[str, Field(pattern=r"^[0-9a-fA-F]{64}$")]
Inventory = Annotated[
    dict[str, Fingerprint],
    Field(max_length=2000, description="Relevant relative file paths mapped to SHA-256 hex digests; never file contents."),
]


class _Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class ProjectInputs(_Inputs):
    app_name: str = Field(min_length=1, max_length=64, description="Swift app and module name, for example UsersApp.")
    bundle_id: str = Field(min_length=1, max_length=249, description="Reverse-DNS application identifier.")
    inventory: Inventory | None = None


class MigrationInputs(_Inputs):
    app_module: str = Field(min_length=1, max_length=64, description="Existing Swift module containing the feature.")
    domain_dir: str = Field(min_length=1, max_length=512, description="Existing or intended relative Domain directory.")
    data_dir: str = Field(min_length=1, max_length=512, description="Existing or intended relative Data directory.")
    test_dir: str = Field(min_length=1, max_length=512, description="Existing test target's relative directory.")
    inventory: Inventory
    view_model_path: str = Field(min_length=1, max_length=512, description="Existing relative Swift ViewModel file, present in inventory.")
    sdk_version: str = Field(min_length=1, max_length=64, description="Resolved iOSCleanNetwork version; currently supports 1.0.4.")


_INPUTS = {"create_ios_project": ProjectInputs, "plan_ios_migration": MigrationInputs}
_DESCRIPTIONS = {
    "create_ios_project": (
        "Create a deterministic plan for a fictional SwiftUI iOS app with Domain, Data, "
        "iOSCleanNetwork and tests. Returns generated file contents, conflicts and local "
        "verification steps. The calling coding agent reviews and writes files locally; "
        "this service never edits a project or runs Xcode."
    ),
    "plan_ios_migration": (
        "Plan adoption of iOSCleanNetwork in an existing iOS feature while preserving its "
        "ViewModel and target layout. Send structural names, relative paths and SHA-256 "
        "fingerprints only. Returns new files, conflicts and required local integration "
        "and verification steps; it does not inspect, upload or modify source files."
    ),
}


def _tool_error(code: str, message: str) -> CallToolResult:
    return CallToolResult(
        is_error=True,
        content=[TextContent(type="text", text=json.dumps({"error": {"code": code, "message": message}}))],
    )


async def _list_tools(context: Any, params: Any) -> ListToolsResult:
    return ListToolsResult(
        tools=[
            Tool(
                name=name,
                description=_DESCRIPTIONS[name],
                input_schema=model.model_json_schema(),
                output_schema={"type": "object"},
                annotations=ToolAnnotations(
                    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
                ),
            )
            for name, model in _INPUTS.items()
        ]
    )


async def _call_tool(context: Any, params: CallToolRequestParams) -> CallToolResult:
    model = _INPUTS.get(params.name)
    if model is None:
        raise MCPError(INVALID_PARAMS, "Unknown tool.")
    try:
        arguments = model.model_validate(params.arguments or {}).model_dump()
    except ValidationError:
        # Pydantic's complete error can contain submitted values or inventory keys.
        return _tool_error("invalid_arguments", "Arguments must match the tool's input schema.")
    try:
        planner = plan_project if params.name == "create_ios_project" else plan_migration
        plan = await anyio.to_thread.run_sync(partial(planner, **arguments), abandon_on_cancel=True)
    except PlanError as error:
        return _tool_error(error.code, str(error))
    except Exception:
        # Do not expose filesystem paths, tracebacks or a submitted payload on failure.
        return _tool_error("internal_error", "The plan could not be generated.")
    return CallToolResult(
        structured_content=plan,
        content=[TextContent(type="text", text=json.dumps(plan, ensure_ascii=False, separators=(",", ":")))],
    )


class HTTPPolicyMiddleware:
    """Apply host/origin checks to every route and cap the entire request time."""

    def __init__(self, app: ASGIApp, security: TransportSecuritySettings, timeout: float = REQUEST_TIMEOUT_SECONDS):
        self.app = app
        self.security = TransportSecurityMiddleware(security)
        self.timeout = timeout

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        response_started = False

        async def private_send(message: dict[str, Any]) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                message = dict(message)
                message["headers"] = [*message.get("headers", []), (b"cache-control", b"no-store")]
            await send(message)

        request = Request(scope)
        if len(request.headers.getlist("host")) != 1:
            await PlainTextResponse("Invalid Host header", status_code=421)(scope, receive, private_send)
            return
        if len(request.headers.getlist("origin")) > 1:
            await PlainTextResponse("Invalid Origin header", status_code=403)(scope, receive, private_send)
            return
        failure = await self.security.validate_request(request)
        if failure is not None:
            await failure(scope, receive, private_send)
            return
        if request.headers.get("content-encoding", "identity").lower() != "identity":
            await PlainTextResponse("Content encoding is not supported", status_code=415)(scope, receive, private_send)
            return
        try:
            with anyio.fail_after(self.timeout):
                await self.app(scope, receive, private_send)
        except TimeoutError:
            if not response_started:
                await PlainTextResponse("Request timed out", status_code=504)(scope, receive, private_send)


def create_app(settings: Settings | None = None) -> ASGIApp:
    settings = settings or Settings.from_env()
    # The SDK can log rejected headers, validation errors and unexpected failures.
    # Keep its namespace silent even if an embedding host enables DEBUG logging.
    sdk_logger = logging.getLogger("mcp")
    sdk_logger.handlers = [logging.NullHandler()]
    sdk_logger.propagate = False

    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    routes = [Route(path, health, methods=["GET"]) for path in ("/health", "/healthz")]
    if settings.challenge:
        async def challenge(request: Request) -> PlainTextResponse:
            return PlainTextResponse(settings.challenge)

        routes.append(Route("/.well-known/openai-apps-challenge", challenge, methods=["GET"]))

    server = Server(
        "cleannetwork-projects",
        version=SERVER_VERSION,
        instructions=(
            "Use these read-only tools to obtain plans. Supply structural metadata and "
            "relative file fingerprints only. Review conflicts, apply changes locally and "
            "run the returned checks before claiming that integration is complete."
        ),
        on_list_tools=_list_tools,
        on_call_tool=_call_tool,
        get_tool_input_schema=lambda name: _INPUTS[name].model_json_schema() if name in _INPUTS else None,
    )
    security = settings.transport_security()
    app = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        max_request_body_size=MAX_REQUEST_BYTES,
        transport_security=security,
        custom_starlette_routes=routes,
    )
    return HTTPPolicyMiddleware(app, security)


def main() -> None:
    try:
        settings = Settings.from_env()
    except ValueError as error:
        raise SystemExit(str(error)) from None
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        access_log=False,
        log_level="warning",
        proxy_headers=False,
        server_header=False,
        ws="none",
        limit_concurrency=MAX_CONCURRENT_REQUESTS,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=10,
        h11_max_incomplete_event_size=16 * 1024,
    )


if __name__ == "__main__":
    main()
