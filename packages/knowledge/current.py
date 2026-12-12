"""Etkin paketi kurulumun güvenilir uygulama yayınıyla eşleştirir."""
import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

from cryptography.exceptions import InvalidSignature

from packages.contracts import parse_json, read_manifest
from packages.knowledge import file_digest, open_package


IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
HEX = re.compile(r"[0-9a-f]{64}")


def signed_json(data, key):
    if len(data) > 1024 * 1024:
        raise ValueError("RECEIPT_LIMIT")
    try:
        envelope = parse_json(data)
        if set(envelope) != {"payload", "signature"}:
            raise ValueError
        payload = envelope["payload"]
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        key.verify(bytes.fromhex(envelope["signature"]), raw)
        if set(payload) != {"project_id", "environment", "application_release_id", "candidate_sha256", "sources"}:
            raise ValueError
        if not HEX.fullmatch(payload["candidate_sha256"]) or not isinstance(payload["sources"], dict):
            raise ValueError
        return payload
    except (ValueError, TypeError, KeyError, InvalidSignature):
        raise ValueError("RECEIPT_INVALID") from None


def verify_receipt(manifest, receipt, expected_release, environment):
    if (receipt["application_release_id"], receipt["environment"], receipt["project_id"]) != (
        expected_release, environment, manifest["project_id"]
    ):
        raise ValueError("DEPLOYMENT_MISMATCH")
    expected = set(manifest["coverage"]["expected_source_keys"])
    items = manifest["source_snapshot"]["items"]
    actual = {item["source_key"]: {
        "component_id": item["component_id"], "revision": item["revision"], "content_sha256": item["content_sha256"],
    } for item in items}
    if set(actual) != expected or actual != receipt["sources"] or manifest["coverage"]["blocking_issue_count"]:
        raise ValueError("RELEASE_SOURCES_MISMATCH")


def candidate_digest(manifest):
    candidate = deepcopy(manifest)
    candidate["source_snapshot"]["production_status"] = "unverified"
    candidate["compatibility"].update(activation_allowed=False, application_release_id=None)
    document = json.dumps(candidate, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(document).hexdigest()


def read_bounded(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("CONTROL_FILE_INVALID")
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError("CONTROL_FILE_LIMIT")
    return data


def read_pointer(root):
    data = read_bounded(root / "current.json", 8192)
    pointer = parse_json(data)
    try:
        if set(pointer) != {"package_id", "manifest_sha256", "application_release_id", "activation_sequence"}:
            raise ValueError
        if not IDENTIFIER.fullmatch(pointer["package_id"]) or not HEX.fullmatch(pointer["manifest_sha256"]):
            raise ValueError
        sequence = pointer["activation_sequence"]
        if type(sequence) is not int or sequence < 1:
            raise ValueError
        return pointer
    except (KeyError, TypeError, ValueError):
        raise ValueError("ACTIVE_POINTER_INVALID") from None


class CurrentPackage:
    def __init__(self, root: Path, project, expected_release, environment, receipt_key):
        if not expected_release or project not in {"gpu", "sky"} or not environment:
            raise ValueError("RUNTIME_CONFIG_INVALID")
        self.root = root
        self.project = project
        self.expected_release = expected_release
        self.environment = environment
        self.receipt_key = receipt_key

    def __call__(self):
        pointer = read_pointer(self.root)
        if pointer["application_release_id"] != self.expected_release:
            raise ValueError("DEPLOYMENT_MISMATCH")
        package = pointer["package_id"]
        releases = self.root / "releases"
        directory = releases / package
        if releases.resolve().parent != self.root.resolve() or directory.resolve().parent != releases.resolve():
            raise ValueError("RELEASE_PATH_INVALID")
        if directory.is_symlink() or directory.is_junction():
            raise ValueError("RELEASE_PATH_INVALID")
        manifest_file = directory / "manifest.json"
        manifest = read_manifest(manifest_file)
        if file_digest(manifest_file) != pointer["manifest_sha256"] or manifest["package_id"] != package:
            raise ValueError("RELEASE_HASH_MISMATCH")
        if not manifest["compatibility"]["activation_allowed"] or manifest["compatibility"]["application_release_id"] != self.expected_release:
            raise ValueError("DEPLOYMENT_MISMATCH")
        receipt = signed_json(read_bounded(self.root / "receipts" / f"{package}.json", 1024*1024), self.receipt_key)
        verify_receipt(manifest, receipt, self.expected_release, self.environment)
        if candidate_digest(manifest) != receipt["candidate_sha256"]:
            raise ValueError("RECEIPT_MANIFEST_MISMATCH")
        loaded, db = open_package(directory, self.project)
        if manifest != loaded:
            db.close()
            raise ValueError("RELEASE_MANIFEST_CHANGED")
        return loaded, db
