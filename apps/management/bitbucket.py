"""Salt okunur Bitbucket Data Center istemcisi."""
import logging
import re
import ssl
from urllib.parse import urlsplit

import httpx

from apps.management.registry import CREDENTIAL, REPO
from packages.contracts import parse_json


REVISION = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
CONTEXT = re.compile(r"(?:/[A-Za-z0-9_-]+)*")
for logger_name in ("httpx", "httpcore"):
    logging.getLogger(logger_name).setLevel(logging.CRITICAL)


def https_origin(value, allow_context=False):
    if re.search(r"[\x00-\x20\x7f\\]", value):
        raise ValueError("ORIGIN_REJECTED")
    parts = urlsplit(value)
    path = parts.path.rstrip("/")
    if (
        parts.scheme != "https" or not parts.hostname or parts.username is not None
        or parts.password is not None or parts.query or parts.fragment or "?" in value or "#" in value
        or (path and (not allow_context or not CONTEXT.fullmatch(path)))
    ):
        raise ValueError("ORIGIN_REJECTED")
    url = httpx.URL(value)
    return url.scheme, url.host, url.port or 443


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
        try:
            with self._client.stream("GET", url, params=parameters) as response:
                if response.status_code != 200 or response.headers.get("content-encoding", "identity") != "identity":
                    raise ValueError("BITBUCKET_READ_REJECTED")
                data, received = bytearray(), 0
                for block in response.iter_bytes(65536):
                    received += len(block)
                    if received > limit:
                        raise ValueError("BITBUCKET_RESPONSE_TOO_LARGE")
                    if destination is None:
                        data.extend(block)
                    else:
                        destination.write(block)
                return bytes(data)
        except httpx.HTTPError:
            raise ValueError("BITBUCKET_TRANSPORT_FAILED") from None

    def pin(self, repository, branch=None):
        url = self._repository(repository)
        try:
            if branch is None:
                branch = parse_json(self._read(f"{url}/default-branch", {}, 65536))["id"]
            if not isinstance(branch, str) or not 1 <= len(branch) <= 256:
                raise ValueError("REF_INVALID")
            body = parse_json(self._read(f"{url}/commits", {"until": branch, "limit": 1}, 262144))
            revision = body["values"][0]["id"]
            if not isinstance(revision, str) or not REVISION.fullmatch(revision):
                raise ValueError("REF_INVALID")
            return revision
        except (TypeError, KeyError, IndexError):
            raise ValueError("BITBUCKET_REF_UNRESOLVED") from None

    def archive(self, repository, revision, destination, maximum_bytes):
        if not REVISION.fullmatch(revision):
            raise ValueError("REF_NOT_PINNED")
        url = self._repository(repository)
        self._read(f"{url}/archive", {"at": revision, "format": "zip"}, maximum_bytes, destination)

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
