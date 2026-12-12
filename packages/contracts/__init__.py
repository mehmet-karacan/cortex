"""Cortex sürümlü sözleşmelerini okur."""
import json
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2] / "sozlesmeler"
SCHEMA_VERSION = 1
FORMATS = FormatChecker()


@FORMATS.checks("date-time", raises=ValueError)
def _rfc3339(value):
    if not isinstance(value, str):
        return True
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        return False
    datetime.fromisoformat(value.upper())
    return True


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("INVALID_JSON_NUMBER")


def parse_json(text):
    return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def read_contract(name):
    return parse_json((ROOT / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def manifest_validator():
    schema = read_contract("manifest.schema.json")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FORMATS)


def read_manifest(path):
    with path.open("rb") as stream:
        data = stream.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("MANIFEST_TOO_LARGE")
    manifest = parse_json(data)
    if not manifest_validator().is_valid(manifest):
        raise ValueError("MANIFEST_SCHEMA_MISMATCH")
    return manifest
