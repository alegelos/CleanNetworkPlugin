"""Exercise the actual command and official MCP clients over loopback HTTP."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

import httpx2
from mcp import Client
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp_types import CallToolRequestParams

from project_tools import server
from project_tools.planner import plan_migration, plan_project

ROOT = Path(__file__).resolve().parents[1]
PROJECT = {"app_name": "UsersApp", "bundle_id": "com.example.usersapp"}
MIGRATION = {
    "app_module": "ExistingApp",
    "domain_dir": "ExistingApp/Domain",
    "data_dir": "ExistingApp/Data",
    "test_dir": "ExistingAppTests",
    "inventory": {"ExistingApp/UsersViewModel.swift": hashlib.sha256(b"fictional existing view model").hexdigest()},
    "view_model_path": "ExistingApp/UsersViewModel.swift",
    "sdk_version": "1.0.4",
}
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": "2025-11-25",
}


class RunningServer:
    def __init__(self, **environment: str):
        self.environment = environment
        self.process: subprocess.Popen[str] | None = None
        self.output = ""

    def __enter__(self) -> RunningServer:
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            self.port = reservation.getsockname()[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.url = f"{self.base_url}/mcp"
        environment = dict(os.environ)
        for key in ("PUBLIC_BASE_URL", "MCP_ALLOWED_ORIGINS", "MCP_ADDITIONAL_HOST_ORIGINS", "OPENAI_APPS_CHALLENGE"):
            environment.pop(key, None)
        environment.update(HOST="127.0.0.1", PORT=str(self.port), PYTHONDONTWRITEBYTECODE="1")
        environment.update(self.environment)
        self.process = subprocess.Popen(
            [sys.executable, "-m", "project_tools.server"],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                self.output = self.process.communicate()[0]
                raise AssertionError(f"Server exited before becoming ready: {self.output}")
            try:
                with opener.open(f"{self.base_url}/healthz", timeout=0.2) as response:
                    if response.status == 200:
                        return self
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                time.sleep(0.025)
        self.__exit__(None, None, None)
        raise AssertionError(f"Server did not become ready: {self.output}")

    def __exit__(self, *args: object) -> None:
        if self.process is None:
            return
        self.process.terminate()
        try:
            self.output = self.process.communicate(timeout=15)[0]
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.output = self.process.communicate(timeout=5)[0]
            raise AssertionError("The server did not shut down after SIGTERM.") from None


class SettingsTests(unittest.TestCase):
    def test_default_is_loopback_and_has_no_public_challenge(self):
        settings = server.Settings.from_env({})
        self.assertEqual((settings.host, settings.port), ("127.0.0.1", 8000))
        self.assertIsNone(settings.public_base_url)
        self.assertIsNone(settings.challenge)
        security = settings.transport_security()
        self.assertTrue(security.enable_dns_rebinding_protection)
        self.assertEqual(security.allowed_hosts, ["127.0.0.1:8000", "localhost:8000", "[::1]:8000"])
        self.assertEqual(security.allowed_origins, [f"http://{host}" for host in security.allowed_hosts])

    def test_public_authority_and_additional_origins_are_explicit(self):
        settings = server.Settings.from_env({
            "HOST": "0.0.0.0", "PORT": "8080", "PUBLIC_BASE_URL": "https://mcp.example.com/",
            "MCP_ALLOWED_ORIGINS": "https://chatgpt.com, https://client.example.com:8443",
        })
        security = settings.transport_security()
        self.assertIn("mcp.example.com", security.allowed_hosts)
        self.assertIn("mcp.example.com:443", security.allowed_hosts)
        self.assertIn("https://chatgpt.com", security.allowed_origins)
        self.assertNotIn("chatgpt.com", security.allowed_hosts)
        self.assertFalse(any("*" in value for value in security.allowed_hosts + security.allowed_origins))

    def test_additional_host_origins_keep_exact_authorities_separate_from_browser_origins(self):
        settings = server.Settings.from_env({
            "PUBLIC_BASE_URL": "https://mcp.example.com",
            "MCP_ADDITIONAL_HOST_ORIGINS": (
                " https://BACKEND.example.com:443/, https://site.example.com:8443, "
                "https://[2001:db8::1], https://[2001:db8::2]:9443, https://192.0.2.1:65535, "
            ),
        })
        security = settings.transport_security()
        self.assertEqual(security.allowed_hosts[3:], [
            "mcp.example.com", "mcp.example.com:443", "backend.example.com", "backend.example.com:443",
            "site.example.com:8443", "[2001:db8::1]", "[2001:db8::1]:443",
            "[2001:db8::2]:9443", "192.0.2.1:65535",
        ])
        self.assertEqual(security.allowed_origins, [
            "http://127.0.0.1:8000", "http://localhost:8000", "http://[::1]:8000",
            "https://mcp.example.com", "https://mcp.example.com:443",
        ])

    def test_additional_host_origins_are_bounded_and_validated_without_a_public_url(self):
        origins = tuple(f"https://site{index}.example.com" for index in range(16))
        security = server.Settings(additional_host_origins=origins).transport_security()
        self.assertEqual(len(security.allowed_hosts), 3 + 2 * len(origins))
        self.assertEqual(len(security.allowed_origins), 3)
        for invalid in (
            "null", "http://backend.example.com", "https://*.example.com", "https://backend.example.com:*",
            "https://[fe80::1%*]",
            "https://user:secret@backend.example.com", "https://backend.example.com/mcp",
            "https://backend.example.com?key=value", "https://backend.example.com#fragment",
            "https://backend.example.com:0", "https://backend.example.com:65536",
            "https://backend.example.com:invalid", "https://back end.example.com",
            "https://backend.example.com\n.attacker.test", "https://[2001:db8::1%" + "x" * 2048 + "]",
        ):
            with self.subTest(origin=invalid), self.assertRaises(ValueError):
                server.Settings.from_env({"MCP_ADDITIONAL_HOST_ORIGINS": invalid})
        with self.assertRaises(ValueError):
            server.Settings.from_env({"MCP_ADDITIONAL_HOST_ORIGINS": ",".join((*origins, "https://extra.example.com"))})
        with self.assertRaises(ValueError):
            server.Settings(additional_host_origins=(*origins, "https://extra.example.com"))

    def test_bad_operator_configuration_fails_closed(self):
        cases = [
            {"PORT": "0"}, {"PORT": "65536"}, {"PORT": "invalid"}, {"HOST": "*"},
            {"PUBLIC_BASE_URL": "http://mcp.example.com"},
            {"PUBLIC_BASE_URL": "https://mcp.example.com/mcp"},
            {"PUBLIC_BASE_URL": "https://*.example.com"},
            {"PUBLIC_BASE_URL": "https://user:secret@mcp.example.com"},
            {"PUBLIC_BASE_URL": "https://mcp.example.com?secret=value"},
            {"PUBLIC_BASE_URL": "https://mcp.example.com:99999"},
            {"MCP_ALLOWED_ORIGINS": "null"},
            {"OPENAI_APPS_CHALLENGE": "token\nextra"},
            {"OPENAI_APPS_CHALLENGE": "x" * 4097},
        ]
        for environment in cases:
            with self.subTest(environment=environment), self.assertRaises(ValueError):
                server.Settings.from_env(environment)


class HTTPTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.running = RunningServer().__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.running.__exit__(None, None, None)
        if cls.running.output:
            raise AssertionError(f"Server emitted unexpected application logs: {cls.running.output}")

    async def rpc(self, method: str, params: dict | None = None, **kwargs) -> httpx2.Response:
        async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
            return await http.post(
                self.running.url,
                headers={**HEADERS, **kwargs.pop("headers", {})},
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                **kwargs,
            )

    async def test_official_initialize_list_and_call_real_project(self):
        response_headers = []

        async def record_headers(response):
            response_headers.append(response.headers)

        async with httpx2.AsyncClient(
            timeout=5, trust_env=False, event_hooks={"response": [record_headers]}
        ) as http:
            async with streamable_http_client(self.running.url, http_client=http) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=5) as client:
                    initialized = await client.initialize()
                    self.assertEqual(initialized.server_info.name, "cleannetwork-projects")
                    tools = (await client.list_tools()).tools
                    self.assertEqual({tool.name for tool in tools}, {"create_ios_project", "plan_ios_migration"})
                    for tool in tools:
                        self.assertFalse(tool.input_schema["additionalProperties"])
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.destructive_hint)
                        self.assertTrue(tool.annotations.idempotent_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                    result = await client.call_tool("create_ios_project", PROJECT)
                    self.assertFalse(result.is_error)
                    self.assertEqual(result.structured_content, plan_project(**PROJECT))
                    self.assertEqual(json.loads(result.content[0].text), result.structured_content)
        self.assertTrue(response_headers)
        self.assertTrue(all("mcp-session-id" not in headers for headers in response_headers))
        self.assertTrue(all(headers.get("cache-control") == "no-store" for headers in response_headers))

    async def test_official_modern_client_calls_real_migration(self):
        async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
            async with Client(streamable_http_client(self.running.url, http_client=http)) as client:
                result = await client.call_tool("plan_ios_migration", MIGRATION)
                self.assertFalse(result.is_error)
                self.assertEqual(result.structured_content, plan_migration(**MIGRATION))
                self.assertNotIn(MIGRATION["view_model_path"], [entry["path"] for entry in result.structured_content["files"]])

    async def test_repeated_plans_have_no_server_side_state(self):
        initial = (await self.rpc("tools/call", {"name": "create_ios_project", "arguments": PROJECT})).json()["result"]
        first = initial["structuredContent"]
        inventory = {entry["path"]: entry["sha256"] for entry in first["files"]}
        repeated = (await self.rpc("tools/call", {
            "name": "create_ios_project", "arguments": {**PROJECT, "inventory": inventory},
        })).json()["result"]["structuredContent"]
        self.assertTrue(all(entry["status"] == "unchanged" and "contents" not in entry for entry in repeated["files"]))
        again = (await self.rpc("tools/call", {"name": "create_ios_project", "arguments": PROJECT})).json()["result"]
        self.assertEqual(again, initial)
        inventory[first["files"][0]["path"]] = "0" * 64
        conflicting = (await self.rpc("tools/call", {
            "name": "create_ios_project", "arguments": {**PROJECT, "inventory": inventory},
        })).json()["result"]["structuredContent"]
        self.assertTrue(conflicting["has_conflicts"])
        self.assertNotIn("contents", next(entry for entry in conflicting["files"] if entry["status"] == "conflict"))

    async def test_invalid_arguments_never_accept_source_or_extra_fields(self):
        cases = [
            {}, {**PROJECT, "app_name": 42}, {**PROJECT, "source": "PRIVATE_SOURCE_SENTINEL"},
            {**PROJECT, "inventory": {"Users.swift": "PRIVATE_SOURCE_SENTINEL"}},
            {**PROJECT, "inventory": "{}"},
        ]
        for arguments in cases:
            with self.subTest(arguments=arguments):
                response = await self.rpc("tools/call", {"name": "create_ios_project", "arguments": arguments})
                result = response.json()["result"]
                self.assertTrue(result["isError"])
                self.assertEqual(json.loads(result["content"][0]["text"])["error"]["code"], "invalid_arguments")
                self.assertNotIn("PRIVATE_SOURCE_SENTINEL", response.text)

    async def test_real_planner_validation_errors_are_tool_errors(self):
        cases = [
            ("create_ios_project", {**PROJECT, "app_name": "../Users"}, "invalid_identifier"),
            ("create_ios_project", {**PROJECT, "inventory": {"../Users.swift": "0" * 64}}, "invalid_path"),
            ("plan_ios_migration", {**MIGRATION, "sdk_version": "999.0.0"}, "unsupported_sdk_version"),
            ("plan_ios_migration", {**MIGRATION, "inventory": {}}, "invalid_view_model"),
        ]
        for name, arguments, expected in cases:
            with self.subTest(expected=expected):
                response = await self.rpc("tools/call", {"name": name, "arguments": arguments})
                result = response.json()["result"]
                self.assertTrue(result["isError"])
                self.assertEqual(json.loads(result["content"][0]["text"])["error"]["code"], expected)

    async def test_unknown_tool_is_a_protocol_error(self):
        response = await self.rpc("tools/call", {"name": "execute_shell", "arguments": {}})
        self.assertEqual(response.json()["error"]["code"], -32602)

    async def test_host_and_origin_validation_remains_enabled(self):
        for headers, expected in [
            ({"Host": "attacker.example.com"}, 421),
            ({"Origin": "https://attacker.example.com"}, 403),
            ({"Origin": "null"}, 403),
            ({"Origin": self.running.base_url}, 200),
        ]:
            with self.subTest(headers=headers):
                response = await self.rpc("tools/list", headers=headers)
                self.assertEqual(response.status_code, expected)

    async def test_both_health_paths_report_status_and_enforce_transport_policy(self):
        async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
            for path in ("/health", "/healthz"):
                with self.subTest(path=path):
                    response = await http.get(self.running.base_url + path)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), {"status": "ok"})
                    self.assertEqual(response.headers["cache-control"], "no-store")
                    for headers, expected in (
                        ({"Host": "attacker.example.com"}, 421),
                        ({"Origin": "https://attacker.example.com"}, 403),
                    ):
                        response = await http.get(self.running.base_url + path, headers=headers)
                        self.assertEqual(response.status_code, expected)

    async def test_duplicate_origin_headers_are_rejected(self):
        async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
            response = await http.post(
                self.running.url,
                headers=[*HEADERS.items(), ("Origin", self.running.base_url), ("Origin", "https://attacker.example.com")],
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            self.assertEqual(response.status_code, 403)

    async def test_bad_json_content_type_and_content_encoding_are_rejected(self):
        async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
            response = await http.post(self.running.url, headers=HEADERS, content=b"{invalid")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["error"]["code"], -32700)
            response = await http.post(self.running.url, headers={**HEADERS, "Content-Type": "text/plain"}, content=b"{}")
            self.assertEqual(response.status_code, 400)
            response = await http.post(self.running.url, headers={**HEADERS, "Content-Encoding": "gzip"}, content=b"{}")
            self.assertEqual(response.status_code, 415)
            response = await http.get(f"{self.running.base_url}/healthz")
            self.assertEqual(response.json(), {"status": "ok"})

    async def test_body_limit_checks_declared_and_chunked_sizes(self):
        async def chunks():
            for _ in range(17):
                yield b" " * (64 * 1024)

        async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
            for body in (b" " * (server.MAX_REQUEST_BYTES + 1), chunks()):
                response = await http.post(self.running.url, headers=HEADERS, content=body)
                self.assertEqual(response.status_code, 413)

    async def test_challenge_and_unrelated_paths_are_absent_by_default(self):
        async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
            for path in ("/.well-known/openai-apps-challenge", "/.env", "/files", "/run"):
                response = await http.get(self.running.base_url + path)
                self.assertEqual(response.status_code, 404)

    async def test_authorized_host_accepts_official_client_and_exact_challenge(self):
        running = RunningServer(
            PUBLIC_BASE_URL="https://mcp.example.com",
            MCP_ALLOWED_ORIGINS="https://chatgpt.com",
            OPENAI_APPS_CHALLENGE="fictional-verification-token",
        )
        await asyncio.to_thread(running.__enter__)
        try:
            async with httpx2.AsyncClient(
                timeout=5, trust_env=False, headers={"Host": "mcp.example.com", "Origin": "https://chatgpt.com"}
            ) as http:
                async with Client(streamable_http_client(running.url, http_client=http)) as client:
                    result = await client.call_tool("create_ios_project", PROJECT)
                    self.assertEqual(result.structured_content, plan_project(**PROJECT))
                response = await http.get(running.base_url + "/.well-known/openai-apps-challenge")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.text, "fictional-verification-token")
                self.assertEqual(response.headers["cache-control"], "no-store")
                response = await http.get(running.base_url + "/healthz", headers={"Host": "mcp.example.com.attacker.test"})
                self.assertEqual(response.status_code, 421)
        finally:
            await asyncio.to_thread(running.__exit__, None, None, None)
        self.assertEqual(running.output, "")

    async def test_proxy_host_aliases_accept_clients_without_granting_browser_origins(self):
        running = RunningServer(
            PUBLIC_BASE_URL="https://mcp.example.com",
            MCP_ADDITIONAL_HOST_ORIGINS="https://backend.example.com,https://site.example.com:8443,https://[2001:db8::1]",
            MCP_ALLOWED_ORIGINS="https://chatgpt.com",
            OPENAI_APPS_CHALLENGE="fictional-proxy-token",
        )
        await asyncio.to_thread(running.__enter__)
        try:
            async with httpx2.AsyncClient(timeout=5, trust_env=False) as http:
                for host in ("backend.example.com", "backend.example.com:443", "site.example.com:8443", "[2001:db8::1]:443"):
                    with self.subTest(host=host):
                        http.headers.update({"Host": host, "Origin": "https://chatgpt.com"})
                        async with Client(streamable_http_client(running.url, http_client=http)) as client:
                            result = await client.call_tool("create_ios_project", PROJECT)
                            self.assertEqual(result.structured_content, plan_project(**PROJECT))
                        for path in ("/health", "/healthz", "/.well-known/openai-apps-challenge"):
                            response = await http.get(running.base_url + path)
                            self.assertEqual(response.status_code, 200)
                for origin in ("https://backend.example.com", "https://site.example.com:8443", "https://[2001:db8::1]"):
                    with self.subTest(origin=origin):
                        response = await http.post(
                            running.url, headers={**HEADERS, "Origin": origin},
                            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                        )
                        self.assertEqual(response.status_code, 403)
                for host in (
                    "backend.example.com.attacker.test", "attacker.backend.example.com", "backend.example.com:8443",
                    "site.example.com", "site.example.com:443", "[2001:db8::1]:8443", "chatgpt.com",
                ):
                    with self.subTest(host=host):
                        response = await http.get(running.base_url + "/health", headers={"Host": host})
                        self.assertEqual(response.status_code, 421)
        finally:
            await asyncio.to_thread(running.__exit__, None, None, None)
        self.assertEqual(running.output, "")


class FailureBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_unexpected_planner_failure_is_sanitized(self):
        # Failure injection only; successful transport tests always run real planners.
        with patch.object(server, "plan_project", side_effect=RuntimeError("PRIVATE_FAILURE_SENTINEL")):
            result = await server._call_tool(None, CallToolRequestParams(name="create_ios_project", arguments=PROJECT))
        self.assertTrue(result.is_error)
        self.assertEqual(json.loads(result.content[0].text)["error"]["code"], "internal_error")
        self.assertNotIn("PRIVATE_FAILURE_SENTINEL", result.content[0].text)

    async def test_request_deadline_includes_reading_a_slow_body(self):
        # The boundary wraps the complete ASGI request, including the SDK's body reader.
        async def slow_app(scope, receive, send):
            await receive()

        async def stalled_body():
            await asyncio.sleep(1)
            return {"type": "http.request", "body": b"", "more_body": False}

        messages = []

        async def capture(message):
            messages.append(message)

        app = server.HTTPPolicyMiddleware(slow_app, server.Settings().transport_security(), timeout=0.01)
        await app(
            {"type": "http", "method": "POST", "path": "/mcp", "headers": [(b"host", b"127.0.0.1:8000")]},
            stalled_body,
            capture,
        )
        self.assertEqual(messages[0]["status"], 504)
        self.assertEqual(messages[1]["body"], b"Request timed out")


if __name__ == "__main__":
    unittest.main()
