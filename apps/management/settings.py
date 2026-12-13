import os
import re
import json
import tempfile
from contextlib import contextmanager
from io import StringIO
from pathlib import Path

from dotenv import dotenv_values
from dotenv.parser import parse_stream

from apps.management.local_permissions import is_reparse, verify_private


SECRET_NAMES = frozenset({
    "BITBUCKET_BASE_URL", "BITBUCKET_USERNAME", "BITBUCKET_TOKEN", "BITBUCKET_PASSWORD",
    "LITELLM_BASE_URL", "LITELLM_API_KEY", "LITELLM_QUERY_API_KEY",
    "PI_LITELLM_ALLOWED_ORIGIN", "PI_GIT_ALLOWED_ORIGIN", "PI_CA_BUNDLE",
    "PI_ORACLE_TARGETS_FILE", "PI_ORACLE_CA_BUNDLE",
})
REPO_ROOT = Path(__file__).resolve().parents[2]
BUILD_FIELDS = {
    "maximum_nano_usd": "CORTEX_BUILD_MODEL_MAX_NANO_USD",
    "maximum_requests": "CORTEX_BUILD_MODEL_MAX_ATTEMPTS",
    "analysis_workers": "CORTEX_BUILD_ANALYSIS_WORKERS",
    "revision": "CORTEX_BUILD_MODEL_REVISION",
    "encoding": "CORTEX_BUILD_EMBEDDING_ENCODING",
    "embedding_deployment_sha256": "CORTEX_BUILD_EMBEDDING_DEPLOYMENT_SHA256",
    "discovery": "CORTEX_BUILD_DISCOVERY_MODEL",
    "specialist": "CORTEX_BUILD_SPECIALIST_MODEL",
    "synthesis": "CORTEX_BUILD_SYNTHESIS_MODEL",
    "verification": "CORTEX_BUILD_VERIFICATION_MODEL",
}
MANAGED_NAMES = frozenset({
    "LITELLM_BASE_URL", "LITELLM_API_KEY", "BITBUCKET_BASE_URL", "BITBUCKET_USERNAME",
    "BITBUCKET_TOKEN", "BITBUCKET_PASSWORD", "CORTEX_BITBUCKET_AUTHENTICATION", *BUILD_FIELDS.values(),
})
FILE_LIMIT = 1024 ** 2
BITBUCKET_PROFILE_SETTING = re.compile(r"CORTEX_BB_[0-9A-F]{32}_(?:URL|SECRET|USERNAME)")
ORACLE_PROFILE_SETTING = re.compile(r"CORTEX_ORACLE_[A-Z0-9_]{1,72}_PASSWORD")


def secret_name(reference):
    prefix, separator, name = reference.partition(":")
    if prefix != "env" or not separator or (name not in SECRET_NAMES and not BITBUCKET_PROFILE_SETTING.fullmatch(name)
            and not ORACLE_PROFILE_SETTING.fullmatch(name)):
        raise ValueError("SECRET_REF_INVALID")
    return name


def local_secret_path():
    root = os.environ.get("LOCALAPPDATA")
    if not root or not Path(root).is_absolute():
        return None
    path = Path(root) / "cortex" / ".env"
    if any(entry.exists() and (entry.is_symlink() or is_reparse(entry.lstat())) for entry in (path.parent, path)):
        raise ValueError("SECRET_PATH_REJECTED")
    if path.is_symlink() or path.parent.is_symlink() or path.resolve().is_relative_to(REPO_ROOT):
        raise ValueError("SECRET_PATH_REJECTED")
    return path


def settings_values(names):
    values = {name: os.environ.get(name) for name in names}
    if any(value is None for value in values.values()):
        path = local_secret_path()
        if path and path.is_file():
            if path.stat().st_size > FILE_LIMIT:
                raise ValueError("LOCAL_SETTINGS_LIMIT")
            saved = dotenv_values(path, interpolate=False, encoding="utf-8-sig")
            values = {name: saved.get(name) if value is None else value for name, value in values.items()}
    return values


def resolve(reference):
    name = secret_name(reference)
    if ORACLE_PROFILE_SETTING.fullmatch(name) and name not in os.environ:
        verify_settings_location()
    value = settings_values([name])[name]
    if not value or re.search(r"[\x00-\x1f\x7f]", value):
        raise ValueError("SECRET_UNAVAILABLE")
    return value


def bitbucket_authentication(values):
    explicit = values["CORTEX_BITBUCKET_AUTHENTICATION"]
    if explicit is not None:
        return explicit
    return "user_password" if values["BITBUCKET_PASSWORD"] and not values["BITBUCKET_TOKEN"] else "user_token"


@contextmanager
def _lock(path):
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        os.close(os.open(path, flags, 0o600))
    except FileExistsError:
        pass
    verify_private(path)
    with path.open("r+b") as handle:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def verify_settings_location(*, create=False):
    path = local_secret_path()
    if path is None or not path.parent.parent.is_dir():
        raise ValueError("LOCAL_SETTINGS_UNAVAILABLE")
    if create:
        path.parent.mkdir(mode=0o700, exist_ok=True)
    if path.parent.exists():
        verify_private(path.parent, directory=True)
    if path.exists():
        verify_private(path)
    return path


def update_local_settings(changes, validate=None):
    if not changes or any(name not in MANAGED_NAMES and not BITBUCKET_PROFILE_SETTING.fullmatch(name)
                          and not ORACLE_PROFILE_SETTING.fullmatch(name) for name in changes):
        raise ValueError("LOCAL_SETTINGS_FIELDS")
    if any(not isinstance(value, str) or len(value) > 4096 or re.search(r"[\x00-\x1f\x7f]", value)
           for value in changes.values()):
        raise ValueError("LOCAL_SETTINGS_FIELDS")
    if any(name in os.environ for name in changes):
        raise ValueError("PROCESS_OVERRIDE")
    path = verify_settings_location(create=True)
    with _lock(path.parent / ".settings.lock"):
        verify_settings_location()
        if validate is not None:
            validate()
        previous = path.read_bytes() if path.exists() else b""
        if len(previous) > FILE_LIMIT:
            raise ValueError("LOCAL_SETTINGS_LIMIT")
        content = previous.decode("utf-8-sig")
        preserved = "".join(entry.original.string for entry in parse_stream(StringIO(content)) if entry.key not in changes)
        if preserved and not preserved.endswith("\n"):
            preserved += "\n"
        content = preserved + "".join(f"{name}={json.dumps(value, ensure_ascii=False)}\n" for name, value in changes.items())
        data = content.encode("utf-8-sig" if previous.startswith(b"\xef\xbb\xbf") else "utf-8")
        if len(data) > FILE_LIMIT:
            raise ValueError("LOCAL_SETTINGS_LIMIT")
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".settings-", delete=False) as file:
            temporary = Path(file.name)
            try:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
                file.close()
                verify_private(temporary)
                os.replace(temporary, path)
            finally:
                file.close()
                temporary.unlink(missing_ok=True)
