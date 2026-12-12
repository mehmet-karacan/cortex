import os
import re
from pathlib import Path

from dotenv import dotenv_values


SECRET_NAMES = frozenset({
    "BITBUCKET_BASE_URL", "BITBUCKET_USERNAME", "BITBUCKET_TOKEN", "BITBUCKET_PASSWORD",
    "LITELLM_BASE_URL", "LITELLM_API_KEY", "LITELLM_QUERY_API_KEY",
    "PI_LITELLM_ALLOWED_ORIGIN", "PI_GIT_ALLOWED_ORIGIN", "PI_CA_BUNDLE",
})
REPO_ROOT = Path(__file__).resolve().parents[2]


def secret_name(reference):
    prefix, separator, name = reference.partition(":")
    if prefix != "env" or not separator or name not in SECRET_NAMES:
        raise ValueError("SECRET_REF_INVALID")
    return name


def local_secret_path():
    root = os.environ.get("LOCALAPPDATA")
    if not root or not Path(root).is_absolute():
        return None
    path = Path(root) / "cortex" / ".env"
    if path.is_symlink() or path.resolve().is_relative_to(REPO_ROOT):
        raise ValueError("SECRET_PATH_REJECTED")
    return path


def resolve(reference):
    name = secret_name(reference)
    value = os.environ.get(name)
    if value is None:
        path = local_secret_path()
        if path and path.is_file():
            value = dotenv_values(path, interpolate=False).get(name)
    if not value or re.search(r"[\x00-\x1f\x7f]", value):
        raise ValueError("SECRET_UNAVAILABLE")
    return value
