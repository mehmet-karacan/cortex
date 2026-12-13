"""Yönetimin ortak bağlantı ayarları ve sınırlı bağlantı kontrolleri."""
import hmac
import json
import os
import re
import ssl
from ipaddress import ip_address
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from apps.management.bitbucket import Bitbucket, https_origin
from apps.management.build_models import BuildPolicy
from apps.management.embedding_preview import vectors_from_response
from apps.management.models import (
    DEEPSEEK, EMBEDDING, PRICE, QWEN, LiteLLM, ModelFault, build_budget_ceilings, completion_content, model_price, model_registry,
)
from apps.management.registry import CREDENTIAL, now
from apps.management.settings import BUILD_FIELDS, bitbucket_authentication, settings_values, update_local_settings, verify_settings_location
from packages.contracts import parse_json


AUTHENTICATION = "CORTEX_BITBUCKET_AUTHENTICATION"
BITBUCKET_FIELDS = {"base_url": "BITBUCKET_BASE_URL", "username": "BITBUCKET_USERNAME", "authentication": AUTHENTICATION}
LITELLM_FIELDS = {"base_url": "LITELLM_BASE_URL", **BUILD_FIELDS}
BITBUCKET_NAMES = {*BITBUCKET_FIELDS.values(), *CREDENTIAL.values(), "PI_GIT_ALLOWED_ORIGIN", "PI_CA_BUNDLE"}
LITELLM_NAMES = {*LITELLM_FIELDS.values(), "LITELLM_API_KEY", "PI_LITELLM_ALLOWED_ORIGIN", "PI_CA_BUNDLE"}
DEFAULT_ASSIGNMENTS = {"discovery": DEEPSEEK, "specialist": QWEN, "synthesis": DEEPSEEK, "verification": QWEN}
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
BITBUCKET_ERRORS = {
    "BITBUCKET_AUTH_FAILED": "AUTH_REJECTED", "BITBUCKET_TLS_FAILED": "TLS_FAILED",
    "BITBUCKET_TRANSPORT_FAILED": "NETWORK_FAILED", "BITBUCKET_NOT_FOUND": "NOT_FOUND",
    "BITBUCKET_NO_PROJECT_ACCESS": "NO_PROJECT_ACCESS", "BITBUCKET_RATE_LIMIT": "RATE_LIMIT",
}
MODEL_ERRORS = {
    "MODEL_ACCESS_REJECTED": "AUTH_REJECTED", "MODEL_TLS_FAILED": "TLS_FAILED",
    "MODEL_TRANSPORT_UNKNOWN": "NETWORK_FAILED", "MODEL_BLOCKED": "MODEL_UNAVAILABLE",
}
# Son kontrol yalnız bu süreçte ve kontrol edilen ayarlar için geçerlidir.
_TEST_RESULTS = {}
_TEST_KEY = os.urandom(32)


def _result(status, **details):
    return {"status": status, **details}


def _valid_text(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and CONTROL.search(value) is None


def _valid_credential(name, value):
    return _valid_text(value, 4096) and (name == "BITBUCKET_PASSWORD" or value.isascii() and " " not in value)


def _safe_url(value):
    if _valid_text(value, 512):
        try:
            https_origin(value, allow_context=True)
            return value
        except ValueError:
            pass
    return None


def _origin_status(base, approved):
    if not base:
        return "MISSING_ADDRESS"
    if not approved:
        return "ORIGIN_REQUIRED"
    if not _valid_text(base, 512):
        return "ORIGIN_REJECTED"
    try:
        if https_origin(base, allow_context=True) == https_origin(approved):
            return "NOT_RUN"
    except ValueError:
        pass
    return "ORIGIN_REJECTED"


def _signature(values):
    return hmac.digest(_TEST_KEY, json.dumps(values, sort_keys=True).encode(), "sha256")


def _test_result(name, values):
    signature, result = _TEST_RESULTS.get(name, (None, None))
    return result if signature == _signature(values) else None


def _bitbucket_state(values):
    authentication = bitbucket_authentication(values)
    field = CREDENTIAL.get(authentication)
    username = values["BITBUCKET_USERNAME"]
    configured = field and _valid_credential(field, values[field]) and (
        authentication != "user_password" or _valid_text(username, 256))
    if not field:
        status = "AUTH_METHOD_INVALID"
    elif not configured:
        status = "MISSING_CREDENTIAL"
    else:
        status = _origin_status(values["BITBUCKET_BASE_URL"], values["PI_GIT_ALLOWED_ORIGIN"])
    return authentication, field, bool(configured), status


def bitbucket_configuration():
    try:
        values = settings_values(BITBUCKET_NAMES)
    except (ValueError, OSError):
        return _result("LOCAL_SETTINGS_UNAVAILABLE", credential_configured=False)
    authentication, field, configured, status = _bitbucket_state(values)
    username = values["BITBUCKET_USERNAME"]
    return {
        "base_url": _safe_url(values["BITBUCKET_BASE_URL"]), "username": username if _valid_text(username, 256) else None,
        "authentication": authentication if field else None, "credential_configured": configured,
        "override_fields": [key for key, name in BITBUCKET_FIELDS.items() if name in os.environ],
        "credential_override_methods": [method for method, name in CREDENTIAL.items() if name in os.environ],
        **(_test_result("bitbucket", values) or _result(status)),
    }


def _make_bitbucket(values, authentication, credential, transport):
    return Bitbucket(base_url=values["BITBUCKET_BASE_URL"], origin=values["PI_GIT_ALLOWED_ORIGIN"],
                     authentication=authentication, credential=values[credential], username=values["BITBUCKET_USERNAME"],
                     ca_file=values["PI_CA_BUNDLE"] or None, transport=transport)


def bitbucket_client(*, transport=None):
    values = settings_values(BITBUCKET_NAMES)
    authentication, field, _configured, status = _bitbucket_state(values)
    if status != "NOT_RUN":
        raise ValueError(status)
    return _make_bitbucket(values, authentication, field, transport)


def _litellm_state(values):
    if not _valid_credential("LITELLM_API_KEY", values["LITELLM_API_KEY"]):
        return "MISSING_CREDENTIAL"
    return _origin_status(values["LITELLM_BASE_URL"], values["PI_LITELLM_ALLOWED_ORIGIN"])


def _approved_models():
    return {alias: definition["enabled"] for alias, definition in model_registry().items()} | dict.fromkeys(PRICE, True)


def _policy_inputs(values):
    return {field: values[name] for field, name in BUILD_FIELDS.items()}


def _litellm_configuration():
    try:
        values = settings_values(LITELLM_NAMES)
    except (ValueError, OSError):
        return _result("LOCAL_SETTINGS_UNAVAILABLE", credential_configured=False)
    inputs = _policy_inputs(values)
    try:
        ceilings = vars(build_budget_ceilings())
    except ModelFault:
        ceilings = None
    try:
        approved = _approved_models()
    except ModelFault:
        approved = dict.fromkeys(PRICE, True)
        policy_status = "PROFILE_INVALID"
    else:
        policy_status = "READY"
        try:
            if BuildPolicy.from_settings(inputs) is None:
                policy_status = "POLICY_REQUIRED"
        except ModelFault as error:
            policy_status = "ROLE_INVALID" if str(error) in {"BUILD_MODEL_ROLES_INVALID", "MODEL_BLOCKED"} else "POLICY_INVALID"
    if ceilings is None:
        policy_status = "BUDGET_CEILINGS_INVALID"
    policy = {"maximum_nano_usd": None, "maximum_requests": None, "analysis_workers": 2,
              "revision": None, "encoding": "float", **DEFAULT_ASSIGNMENTS}
    for key in ("maximum_nano_usd", "maximum_requests", "analysis_workers"):
        actual = inputs[key]
        if actual and re.fullmatch(r"[0-9]{1,13}", actual):
            policy[key] = int(actual)
    if inputs["revision"] and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", inputs["revision"]):
        policy["revision"] = inputs["revision"]
    if inputs["encoding"] in {"float", "base64"}:
        policy["encoding"] = inputs["encoding"]
    for key in DEFAULT_ASSIGNMENTS:
        if inputs[key] in approved:
            policy[key] = inputs[key]
    result = _test_result("litellm", values) or _result(_litellm_state(values))
    visible = result.get("visible_models")
    models = [{"alias": alias, "operation": "embedding" if alias == EMBEDDING else "completion",
               "enabled": enabled, "available": None if visible is None else alias in visible}
              for alias, enabled in sorted(approved.items())]
    return {"base_url": _safe_url(values["LITELLM_BASE_URL"]), "policy": policy, "policy_status": policy_status,
            "budget_ceilings": ceilings,
            "models": models, "credential_configured": _valid_credential("LITELLM_API_KEY", values["LITELLM_API_KEY"]),
            "override_fields": [key for key, name in LITELLM_FIELDS.items() if name in os.environ],
            "credential_override": "LITELLM_API_KEY" in os.environ,
            **{name: value for name, value in result.items() if name != "visible_models"}}


def _changes(values, body, fields):
    changes = {}
    for key, value in body.items():
        name = fields[key]
        if name in os.environ:
            if value != values[name]:
                raise ValueError("PROCESS_OVERRIDE")
        elif value != values[name]:
            changes[name] = value
    return changes


def _save_bitbucket(body):
    if set(body) - {*BITBUCKET_FIELDS, "secret"}:
        return _result("INPUT_INVALID")
    values = settings_values(BITBUCKET_NAMES)
    current_auth = bitbucket_authentication(values)
    body = dict(body)
    has_secret = "secret" in body
    secret = body.pop("secret", None)
    auth = body.get("authentication", current_auth)
    if not isinstance(auth, str) or auth not in CREDENTIAL:
        return _result("AUTH_METHOD_INVALID")
    credential = CREDENTIAL[auth]
    if has_secret and not _valid_credential(credential, secret):
        return _result("INPUT_INVALID")
    address = body.get("base_url", values["BITBUCKET_BASE_URL"])
    if "base_url" in body or has_secret:
        if (status := _origin_status(address, values["PI_GIT_ALLOWED_ORIGIN"])) != "NOT_RUN":
            return _result(status)
    if "base_url" in body and not _safe_url(address):
        return _result("ORIGIN_REJECTED")
    if "username" in body and body["username"] != "" and not _valid_text(body["username"], 256):
        return _result("INPUT_INVALID")
    if auth == "user_password" and not _valid_text(body.get("username", values["BITBUCKET_USERNAME"]), 256):
        return _result("MISSING_USERNAME")
    changes = _changes(values, body, BITBUCKET_FIELDS)
    if has_secret:
        if credential in os.environ:
            return _result("PROCESS_OVERRIDE")
        changes[credential] = secret
    if changes:
        update_local_settings(changes)
    return _result("SAVED" if changes else "NO_CHANGES")


def _save_litellm(body):
    if set(body) - {"base_url", "secret", "policy"}:
        return _result("INPUT_INVALID")
    values = settings_values(LITELLM_NAMES)
    address = body.get("base_url", values["LITELLM_BASE_URL"])
    if "base_url" in body or "secret" in body:
        if (status := _origin_status(address, values["PI_LITELLM_ALLOWED_ORIGIN"])) != "NOT_RUN":
            return _result(status)
    if "base_url" in body and not _safe_url(address):
        return _result("ORIGIN_REJECTED")
    changes = _changes(values, {"base_url": address}, LITELLM_FIELDS) if "base_url" in body else {}
    validate = None
    if "policy" in body:
        policy = body["policy"]
        if not isinstance(policy, dict) or not policy.keys() <= BUILD_FIELDS.keys():
            return _result("INPUT_INVALID")
        clean = {}
        for key, value in policy.items():
            if key in {"maximum_nano_usd", "maximum_requests", "analysis_workers"}:
                if type(value) is not int:
                    return _result("POLICY_INVALID")
                clean[key] = str(value)
            elif not _valid_text(value, 126):
                return _result("ROLE_INVALID" if key in DEFAULT_ASSIGNMENTS else "POLICY_INVALID")
            else:
                clean[key] = value
        changes.update(_changes(values, clean, BUILD_FIELDS))
        def validate():
            effective = settings_values(BUILD_FIELDS.values()) | changes
            if BuildPolicy.from_settings(_policy_inputs(effective)) is None:
                raise ModelFault("BUILD_MODEL_POLICY_REQUIRED")
    if "secret" in body:
        if not _valid_credential("LITELLM_API_KEY", body["secret"]):
            return _result("INPUT_INVALID")
        if "LITELLM_API_KEY" in os.environ:
            return _result("PROCESS_OVERRIDE")
        changes["LITELLM_API_KEY"] = body["secret"]
    try:
        if changes:
            update_local_settings(changes, validate)
        elif validate:
            validate()
    except ModelFault as error:
        codes = {"BUILD_MODEL_POLICY_REQUIRED": "POLICY_REQUIRED", "MODEL_BLOCKED": "ROLE_INVALID",
                 "BUILD_MODEL_ROLES_INVALID": "ROLE_INVALID", "MODEL_PROFILE_CONFIG_INVALID": "PROFILE_INVALID",
                 "BUILD_BUDGET_CEILINGS_INVALID": "BUDGET_CEILINGS_INVALID",
                 "BUILD_BUDGET_CEILING_EXCEEDED": "BUDGET_CEILING_EXCEEDED"}
        return _result(codes.get(str(error), "POLICY_INVALID"))
    return _result("SAVED" if changes else "NO_CHANGES")


def _check_bitbucket():
    values = settings_values(BITBUCKET_NAMES)
    auth, field, _configured, status = _bitbucket_state(values)
    if status == "NOT_RUN":
        try:
            with _make_bitbucket(values, auth, field, None) as client:
                client.check_connection()
            status = "PASS"
        except (OSError, ssl.SSLError):
            status = "TLS_FAILED"
        except (ValueError, RecursionError) as error:
            status = BITBUCKET_ERRORS.get(str(error), "RESPONSE_REJECTED")
    result = _result(status, checked_at=now())
    _TEST_RESULTS["bitbucket"] = _signature(values), result
    return result


def _model_status(error):
    if error.response_status == 429:
        return "RATE_LIMIT"
    if error.response_status == 404:
        return "MODEL_UNAVAILABLE"
    if error.response_status == 402:
        return "BUDGET_EXCEEDED"
    if error.response_status and error.response_status >= 500:
        return "SERVICE_UNAVAILABLE"
    return MODEL_ERRORS.get(str(error), "RESPONSE_REJECTED")


def _model_checks(client, policy):
    if policy is None:
        return _result("POLICY_REQUIRED")
    completion_in, completion_out, _ = model_price(policy.discovery)
    embedding_in, _, _ = model_price(EMBEDDING)
    # Sabit iki kısa çağrı, yeniden deneme yok. Rezervasyon JSON ve protokol ek yükünü de kapsar.
    maximum_output = 64
    if 384 * completion_in + maximum_output * completion_out + 128 * embedding_in > policy.budget.nano_usd:
        return _result("BUDGET_EXCEEDED")
    checks = {}
    try:
        response = client.call(policy.discovery, "completion", {"messages": [
            {"role": "user", "content": 'Return only this JSON object: {"status":"ok"}'}],
            "max_tokens": maximum_output, "stream": False})
        if not completion_content(response).strip():
            raise ModelFault("COMPLETION_SHAPE_INVALID")
        checks["completion"] = "PASS"
    except ModelFault as error:
        checks["completion"] = _model_status(error)
    try:
        request = {"input": ["Cortex bağlantı denemesi."]}
        if policy.encoding == "base64":
            request["encoding_format"] = "base64"
        vectors_from_response(client.call(EMBEDDING, "embedding", request), 1)
        checks["embedding"] = "PASS"
    except ModelFault as error:
        checks["embedding"] = _model_status(error)
    status = next((value for value in checks.values() if value != "PASS"), "PASS")
    return _result(status, checks=checks)


def _check_litellm():
    values = settings_values(LITELLM_NAMES)
    status = _litellm_state(values)
    if status != "NOT_RUN":
        return _result(status)
    try:
        approved = _approved_models()
    except ModelFault:
        return _result("PROFILE_INVALID")
    visible, listing_status = None, "NOT_RUN"
    try:
        with LiteLLM(base=values["LITELLM_BASE_URL"], origin=values["PI_LITELLM_ALLOWED_ORIGIN"],
                     key=values["LITELLM_API_KEY"], ca_file=values["PI_CA_BUNDLE"] or None) as client:
            try:
                visible = sorted(client.available_models() & approved.keys())
                listing_status = "PASS"
            except ModelFault as error:
                listing_status = _model_status(error)
            try:
                policy = BuildPolicy.from_settings(_policy_inputs(values))
            except ModelFault:
                result = _result("POLICY_INVALID")
            else:
                result = _model_checks(client, policy)
    except (OSError, ssl.SSLError):
        result = _result("TLS_FAILED")
    result.update(checked_at=now(), listing_status=listing_status, visible_models=visible)
    _TEST_RESULTS["litellm"] = _signature(values), result
    return {field: value for field, value in result.items() if field != "visible_models"}


def _loopback(host):
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def require_secure_settings_channel(request, origin):
    trusted = urlsplit(origin)
    if (request.headers.getlist("host") != [trusted.netloc] or request.scope["scheme"] != trusted.scheme
        or not (trusted.scheme == "https" or trusted.scheme == "http" and request.client
                and (trusted.hostname == "localhost" or _loopback(trusted.hostname)) and _loopback(request.client.host))):
        raise HTTPException(403, "SECURE_SETTINGS_CHANNEL_REQUIRED")


def register_connection_settings(app, authorized, origin, *, on_litellm_changed=None):
    def verify_request(request):
        authorized(request, "settings:manage")
        require_secure_settings_channel(request, origin)

    def response(body):
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/settings/connections")
    def connections(request: Request):
        verify_request(request)
        try:
            verify_settings_location()
            writable = True
        except (ValueError, OSError):
            writable = False
        return response({"local_write_available": writable, "litellm": _litellm_configuration(),
                         "bitbucket": bitbucket_configuration()})

    async def save(request, update):
        verify_request(request)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise HTTPException(415, "INPUT_INVALID")
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 16 * 1024:
                raise HTTPException(413, "INPUT_LIMIT")
            raw.extend(chunk)
        try:
            body = parse_json(raw)
        except (ValueError, RecursionError):
            return response(_result("INPUT_INVALID"))
        if not isinstance(body, dict):
            return response(_result("INPUT_INVALID"))
        try:
            return response(await run_in_threadpool(update, body))
        except (ValueError, OSError) as error:
            status = "PROCESS_OVERRIDE" if str(error) == "PROCESS_OVERRIDE" else "LOCAL_SETTINGS_UNAVAILABLE"
            return response(_result(status))

    def check(request, test):
        verify_request(request)
        try:
            return response(test())
        except (ValueError, OSError):
            return response(_result("LOCAL_SETTINGS_UNAVAILABLE"))

    @app.put("/api/v1/settings/bitbucket")
    async def save_bitbucket(request: Request):
        return await save(request, _save_bitbucket)

    @app.put("/api/v1/settings/litellm")
    async def save_litellm(request: Request):
        def update(body):
            result = _save_litellm(body)
            if on_litellm_changed and result["status"] == "SAVED" and body.keys() & {"base_url", "secret"}:
                on_litellm_changed()
            return result
        return await save(request, update)

    @app.post("/api/v1/settings/bitbucket/test")
    def test_bitbucket(request: Request):
        return check(request, _check_bitbucket)

    @app.post("/api/v1/settings/litellm/test")
    def test_litellm(request: Request):
        return check(request, _check_litellm)
