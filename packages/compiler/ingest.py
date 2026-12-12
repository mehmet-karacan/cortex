"""Yerel kaynakların güvenli ve deterministik envanteri."""
import hashlib
import io
import json
import re
import stat
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException


@dataclass(frozen=True)
class Limits:
    archive: int = 128 * 1024 * 1024
    file: int = 32 * 1024 * 1024
    total: int = 384 * 1024 * 1024
    entries: int = 40000
    ratio: int = 250
    xml_depth: int = 64
    xml_nodes: int = 750000


@dataclass(frozen=True)
class SourceFile:
    path: str
    sha256: str
    text: str | None
    status: str


SIGNATURE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"(?im:(?:password|passwd|secret|api[_-]?key|token|jdbc[_-]?url)\s*[=:]\s*['\"]?\S+)"
    r"|(?i:jdbc:[a-z]+:|https://[^/\s@]+:[^/\s@]+@)"
)
SENSITIVE_XML = re.compile(r"PASS(WOR)?D|PASSWD|SECRET|TOKEN|CREDENTIAL|JDBC|DBURL|USERNAME|USER_NAME", re.I)
EXCLUDED_DIRS = {
    ".git", "node_modules", "build", "dist", "target", "_next", ".next", "__pycache__",
    "logs", "secrets", "credentials",
}
ALLOWED = {".sql", ".ddl", ".pks", ".pkb", ".xml", ".jrxml", ".java", ".ts", ".tsx", ".js", ".jsx",
           ".json", ".md", ".txt", ".csv", ".py"}
RESERVED = re.compile(r"(?i:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\..*)?")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def relative_path(value):
    path = unicodedata.normalize("NFKC", value)
    parts = path.split("/")
    if len(path) > 1024 or len(parts) > 40 or any(
        not part or part in {".", ".."} or part.endswith((" ", ".")) or RESERVED.fullmatch(part)
        or any(character in '<>:"|?*\\' or ord(character) < 32 or ord(character) == 127 for character in part)
        for part in parts
    ):
        raise ValueError("SOURCE_PATH_REJECTED")
    return path


def file_status(path):
    parts = path.casefold().split("/")
    name, suffix = parts[-1], Path(parts[-1]).suffix
    if (
        name.startswith((".env", "id_rsa", "id_ed25519")) or suffix in {".pem", ".p12", ".key", ".pfx"}
        or "credential" in name or "secret" in name
    ):
        return "SECRET_EXCLUDED"
    if (
        set(parts[:-1]) & EXCLUDED_DIRS or name.endswith((".min.js", ".bundle.js", ".map", ".d.ts"))
    ):
        return "GENERATED_EXCLUDED"
    if suffix not in ALLOWED:
        return "UNSUPPORTED_FORMAT"
    return None


def sanitized_xml(data, limits):
    tree = None
    stack = []
    count = 0
    try:
        for event, node in ElementTree.iterparse(
            io.BytesIO(data), events=("start", "end"), forbid_dtd=True,
            forbid_entities=True, forbid_external=True,
        ):
            if event == "start":
                if tree is None:
                    tree = node
                stack.append(node)
                count += 1
                if len(stack) > limits.xml_depth or count > limits.xml_nodes:
                    raise ValueError("XML_RESOURCE_LIMIT")
                continue
            stack.pop()
            name = node.attrib.get("name", node.attrib.get("Name", ""))
            if SENSITIVE_XML.search(node.tag) or SENSITIVE_XML.search(name):
                if not stack:
                    raise ValueError("XML_SECRET_EXCLUDED")
                stack[-1].remove(node)
            else:
                for key in list(node.attrib):
                    if SENSITIVE_XML.search(key):
                        del node.attrib[key]
        return ElementTree.tostring(tree, encoding="unicode")
    except (ElementTree.ParseError, DefusedXmlException, LookupError):
        raise ValueError("XML_REJECTED") from None


def inspect(path, data, limits, *, kind=None):
    declared = file_status(path)
    original_digest = digest(data)
    if declared:
        return SourceFile(path, original_digest, None, declared)
    if kind == "odi_export" and Path(path).suffix.casefold() == ".xml":
        from packages.compiler.odi import sanitize_odi
        text = sanitize_odi(data)
    elif Path(path).suffix.casefold() in {".xml", ".jrxml"}:
        text = sanitized_xml(data, limits)
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return SourceFile(path, original_digest, None, "ENCODING_UNSUPPORTED")
    if SIGNATURE.search(text):
        return SourceFile(path, original_digest, None, "SECRET_EXCLUDED")
    if "\x00" in text:
        return SourceFile(path, original_digest, None, "ENCODING_UNSUPPORTED")
    return SourceFile(path, original_digest, text, "ACCEPTED")


def import_archive(stream, limits=Limits(), *, kind=None):
    stream.seek(0, io.SEEK_END)
    if stream.tell() > limits.archive:
        raise ValueError("ARCHIVE_RESOURCE_LIMIT")
    stream.seek(0)
    try:
        with zipfile.ZipFile(stream) as archive:
            members = archive.infolist()
            if len(members) > limits.entries:
                raise ValueError("ARCHIVE_RESOURCE_LIMIT")
            paths = set()
            total = 0
            files = []
            for entry in members:
                original = entry.orig_filename.removesuffix("/") if entry.is_dir() else entry.orig_filename
                path = relative_path(original)
                folded = path.casefold()
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if folded in paths or mode not in {0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG}:
                    raise ValueError("ARCHIVE_MEMBER_REJECTED")
                paths.add(folded)
                if entry.is_dir():
                    continue
                if entry.file_size > limits.file or entry.file_size > max(entry.compress_size, 1) * limits.ratio:
                    raise ValueError("ARCHIVE_RESOURCE_LIMIT")
                with archive.open(entry) as source:
                    data = source.read(limits.file + 1)
                total += len(data)
                if len(data) != entry.file_size or total > limits.total:
                    raise ValueError("ARCHIVE_RESOURCE_LIMIT")
                files.append(inspect(path, data, limits, kind=kind))
            file_paths = {file.path.casefold() for file in files}
            for path in paths:
                parents = ("/".join(path.split("/")[:i]) for i in range(1, path.count("/") + 1))
                if any(parent in file_paths for parent in parents):
                    raise ValueError("ARCHIVE_MEMBER_REJECTED")
            return tuple(sorted(files, key=lambda file: file.path))
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError):
        raise ValueError("ARCHIVE_REJECTED") from None


def import_file(stream, name, limits=Limits(), *, kind=None):
    path = relative_path(name)
    data = stream.read(limits.file + 1)
    if len(data) > limits.file:
        raise ValueError("FILE_RESOURCE_LIMIT")
    return inspect(path, data, limits, kind=kind)


def inventory_hash(files):
    entries = [(file.path, file.sha256, file.status, digest(file.text.encode()) if file.text is not None else None)
               for file in sorted(files, key=lambda item: item.path)]
    return digest(json.dumps(entries, separators=(",", ":"), ensure_ascii=False).encode())
