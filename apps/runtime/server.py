"""Cortex MCP Streamable HTTP sunucusu."""
import anyio
import jwt
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.tools import Tool, ToolResult
from fastmcp.utilities.authorization import require_scopes
from mcp.types import ToolAnnotations
from starlette.middleware import Middleware
from starlette.responses import PlainTextResponse

from apps.runtime.tools import REGISTRY


class RuntimeIdentity(TokenVerifier):
    def __init__(self, issuer, audience, key, project, *, algorithm="RS256"):
        if algorithm not in {"RS256", "EdDSA"} or project not in {"gpu", "sky"}:
            raise ValueError("IDENTITY_CONFIG_INVALID")
        super().__init__(base_url=audience, required_scopes=["catalog:read", f"project:{project}"])
        self.issuer = issuer
        self.audience = audience
        self.key = key
        self.algorithm = algorithm

    async def verify_token(self, token):
        try:
            if len(token) > 16384:
                return None
            claim = jwt.decode(token, self.key, algorithms=[self.algorithm], audience=self.audience,
                               issuer=self.issuer, options={"require": ["sub", "exp", "iss", "aud"], "strict_aud": True})
            subject, raw_scopes, expires = claim["sub"], claim.get("scope"), claim["exp"]
            if not isinstance(subject, str) or not subject or not isinstance(raw_scopes, str):
                return None
            return AccessToken(token=token, client_id=subject, subject=subject, scopes=raw_scopes.split(),
                               resource=self.audience, expires_at=expires)
        except (jwt.PyJWTError, TypeError, ValueError):
            return None


class CatalogTool(Tool):
    def __init__(self, specification, service, *, local=False):
        super().__init__(
            name=specification["name"], title=specification["title"], description=specification["description"],
            parameters=specification["inputSchema"], output_schema=specification["outputSchema"],
            annotations=ToolAnnotations(**specification["annotations"]), timeout=5,
            auth=None if local else require_scopes(*specification["x-required-scopes"]),
        )
        self._service = service
        self._local = local

    async def run(self, arguments):
        if self._local:
            subject, scopes = "yerel", frozenset({"catalog:read", "catalog:source.read"})
        else:
            access = get_access_token()
            if not access or not access.subject:
                raise ToolError("Kimlik doğrulanamadı.")
            subject, scopes = access.subject, frozenset(access.scopes)
        try:
            result = await anyio.to_thread.run_sync(
                self._service.execute, self.name, arguments, subject, scopes
            )
        except (ValueError, PermissionError, OSError):
            raise ToolError("Katalog isteği işlenemedi.") from None
        return ToolResult(structured_content=result, is_error=result["error"] is not None)


class RequestBoundary:
    def __init__(self, application, *, hosts, origins):
        self.application = application
        self.hosts = {host.lower().encode("ascii") for host in hosts}
        self.origins = {origin.encode("ascii") for origin in origins}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            hosts = [value.lower() for name, value in scope["headers"] if name == b"host"]
            origins = [value for name, value in scope["headers"] if name == b"origin"]
            if len(hosts) != 1 or hosts[0] not in self.hosts:
                await PlainTextResponse("Geçersiz Host.", status_code=421)(scope, receive, send)
                return
            if origins and (len(origins) != 1 or origins[0] not in self.origins):
                await PlainTextResponse("Origin reddedildi.", status_code=403)(scope, receive, send)
                return
        await self.application(scope, receive, send)


def http_app(service, identity, hosts, origins):
    if not isinstance(identity, RuntimeIdentity) or not hosts or any("*" in value for value in (*hosts, *origins)):
        raise ValueError("RUNTIME_CONFIG_INVALID")
    return _http_app(service, identity, hosts, origins)


def local_http_app(service, port):
    return _http_app(service, None, [f"127.0.0.1:{port}", f"localhost:{port}"], [])


def _http_app(service, identity, hosts, origins):
    runtime = FastMCP("Cortex", auth=identity, strict_input_validation=True, mask_error_details=True,
                      tasks=False, tools=[CatalogTool(item, service, local=identity is None) for item in REGISTRY.values()])
    return runtime.http_app(path="/mcp", transport="streamable-http", stateless_http=True, json_response=True,
                            middleware=[Middleware(RequestBoundary, hosts=hosts, origins=origins)],
                            host_origin_protection=False,
                            max_request_body_size=16384)
