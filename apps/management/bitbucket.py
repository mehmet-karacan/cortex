"""Salt okunur Bitbucket Data Center istemcisi."""
import logging
import re
import ssl
import time
from urllib.parse import quote, urlsplit

import httpx

from apps.management.registry import CREDENTIAL, REPO
from packages.compiler.ingest import relative_path
from packages.contracts import parse_json


REVISION = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
CONTEXT = re.compile(r"(?:/[A-Za-z0-9_-]+)*")
for logger_name in ("httpx", "httpcore"):
    logging.getLogger(logger_name).setLevel(logging.CRITICAL)


def https_origin(value, allow_context=False):
    if re.search(r"[\x00-\x20\x7f\\]", value):
        raise ValueError("ORIGIN_REJECTED")
    try:
        parts = urlsplit(value)
        url = httpx.URL(value)
    except (ValueError, httpx.InvalidURL):
        raise ValueError("ORIGIN_REJECTED") from None
    path = parts.path.rstrip("/")
    if (
        parts.scheme != "https" or not parts.hostname or parts.username is not None
        or parts.password is not None or parts.query or parts.fragment or "?" in value or "#" in value
        or (path and (not allow_context or not CONTEXT.fullmatch(path)))
    ):
        raise ValueError("ORIGIN_REJECTED")
    return url.scheme, url.host, url.port or 443


def branch_ref(name):
    return "refs/heads/" + name.removeprefix("refs/heads/") if name else None


def certificate_error(error):
    while error is not None:
        if isinstance(error, ssl.SSLError):
            return True
        error = error.__cause__
    return False


class Bitbucket:
    def __init__(self, *, base_url, origin, authentication, credential, username=None, ca_file=None, transport=None):
        if https_origin(base_url, allow_context=True) != https_origin(origin):
            raise ValueError("ORIGIN_REJECTED")
        if authentication not in CREDENTIAL or not credential:
            raise ValueError("AUTH_PROFILE_INVALID")
        auth, headers = None, {"Accept-Encoding": "identity"}
        if authentication == "user_password":
            if not username:
                raise ValueError("AUTH_PROFILE_INVALID")
            auth = httpx.BasicAuth(username, credential)
        else:
            headers["Authorization"] = f"Bearer {credential}"
        self._prefix = base_url.rstrip("/") + "/rest/api/latest/projects"
        self._client = httpx.Client(
            auth=auth, headers=headers, trust_env=False, follow_redirects=False, timeout=15.0,
            verify=ssl.create_default_context(cafile=ca_file), transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._client.close()

    def _repository(self, reference):
        if not REPO.fullmatch(reference):
            raise ValueError("SOURCE_CONFIG_INVALID")
        project, slug = reference.split("/")
        if slug in {".", ".."}:
            raise ValueError("SOURCE_CONFIG_INVALID")
        return f"{self._prefix}/{project}/repos/{slug}"

    def _read(self, url, parameters, limit, destination=None):
        deadline = time.monotonic() + 20
        try:
            with self._client.stream("GET", url, params=parameters) as response:
                failures = {401: "BITBUCKET_AUTH_FAILED", 403: "BITBUCKET_AUTH_FAILED",
                            404: "BITBUCKET_NOT_FOUND", 429: "BITBUCKET_RATE_LIMIT"}
                if response.status_code in failures:
                    raise ValueError(failures[response.status_code])
                if response.status_code != 200 or response.headers.get("content-encoding", "identity") != "identity":
                    raise ValueError("BITBUCKET_READ_REJECTED")
                data, received = bytearray(), 0
                for block in response.iter_bytes(65536):
                    if time.monotonic() > deadline:
                        raise ValueError("BITBUCKET_TRANSPORT_FAILED")
                    received += len(block)
                    if received > limit:
                        raise ValueError("BITBUCKET_RESPONSE_TOO_LARGE")
                    if destination is None:
                        data.extend(block)
                    else:
                        destination.write(block)
                return bytes(data)
        except httpx.HTTPError as error:
            raise ValueError("BITBUCKET_TLS_FAILED" if certificate_error(error)
                             else "BITBUCKET_TRANSPORT_FAILED") from None

    def check_connection(self):
        body = parse_json(self._read(self._prefix, {"limit": 1}, 65536))
        if not isinstance(body, dict) or not isinstance(body.get("values"), list) or len(body["values"]) > 1:
            raise ValueError("BITBUCKET_RESPONSE_INVALID")
        if not body["values"] or not isinstance(body["values"][0], dict) or not body["values"][0].get("key"):
            raise ValueError("BITBUCKET_NO_PROJECT_ACCESS")

    def pin(self, repository, branch=None):
        url = self._repository(repository)
        try:
            if branch is None:
                branch = "refs/heads/" + self.default_branch(repository)
            if not isinstance(branch, str) or not 1 <= len(branch) <= 256:
                raise ValueError("REF_INVALID")
            body = parse_json(self._read(f"{url}/commits", {"until": branch, "limit": 1}, 262144))
            revision = body["values"][0]["id"]
            if not isinstance(revision, str) or not REVISION.fullmatch(revision):
                raise ValueError("REF_INVALID")
            return revision
        except (TypeError, KeyError, IndexError):
            raise ValueError("BITBUCKET_REF_UNRESOLVED") from None

    def default_branch(self, repository):
        resource = self._repository(repository)
        result = parse_json(self._read(f"{resource}/default-branch", {}, 65536))
        value = result.get("id") if isinstance(result, dict) else None
        if not isinstance(value, str) or not value.startswith("refs/heads/") or not 12 <= len(value) <= 256:
            raise ValueError("BITBUCKET_REF_UNRESOLVED")
        return value.removeprefix("refs/heads/")

    def check_directory(self, repository, revision, path):
        if not REVISION.fullmatch(revision):
            raise ValueError("REF_NOT_PINNED")
        resource = self._repository(repository)
        directory = quote(relative_path(path), safe="/")
        try:
            result = parse_json(self._read(f"{resource}/browse/{directory}", {"at": revision, "type": "true"}, 65536))
        except ValueError as error:
            if str(error) == "BITBUCKET_NOT_FOUND":
                raise ValueError("BITBUCKET_PATH_NOT_FOUND") from None
            raise
        if not isinstance(result, dict) or result.get("type") != "DIRECTORY":
            raise ValueError("BITBUCKET_PATH_NOT_FOUND")

    def archive(self, repository, revision, destination, maximum_bytes):
        if not REVISION.fullmatch(revision):
            raise ValueError("REF_NOT_PINNED")
        url = self._repository(repository)
        self._read(f"{url}/archive", {"at": revision, "format": "zip"}, maximum_bytes, destination)

    def repositories(self, start=0):
        if not 0 <= start <= 10000:
            raise ValueError("REF_CURSOR_INVALID")
        url = self._prefix.removesuffix("/projects") + "/repos"
        result = parse_json(self._read(url, {"start": start, "limit": 50}, 512 * 1024))
        try:
            if not isinstance(result["values"], list) or len(result["values"]) > 50:
                raise ValueError("BITBUCKET_RESPONSE_INVALID")
            repos = []
            for item in result["values"]:
                reference = f"{item['project']['key']}/{item['slug']}"
                if REPO.fullmatch(reference) and reference.split("/")[1] not in {".", ".."}:
                    repos.append({"reference": reference})
            cursor = None if result["isLastPage"] else result["nextPageStart"]
            if cursor is not None and (type(cursor) is not int or not start < cursor <= 10000):
                raise ValueError("REF_CURSOR_INVALID")
            return {"items": repos, "next_cursor": str(cursor) if cursor is not None else None}
        except (KeyError, TypeError):
            raise ValueError("BITBUCKET_RESPONSE_INVALID") from None

    def branches(self, repository, start=0):
        if not 0 <= start <= 10000:
            raise ValueError("REF_CURSOR_INVALID")
        resource = self._repository(repository)
        result = parse_json(self._read(f"{resource}/branches", {"start": start, "limit": 50}, 512 * 1024))
        try:
            branches = []
            for item in result["values"]:
                name, revision = item["displayId"], item["latestCommit"]
                if not isinstance(name, str) or not name or len(name) > 256 or not REVISION.fullmatch(revision):
                    raise ValueError("REF_INVALID")
                branches.append(dict(name=name, revision=revision, is_default=item.get("isDefault") is True))
            cursor = None if result["isLastPage"] else str(result["nextPageStart"])
            return {"items": branches, "next_cursor": cursor}
        except (KeyError, TypeError, IndexError):
            raise ValueError("REF_INVALID") from None
