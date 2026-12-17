"""Yerel kaynakların güvenli ve deterministik envanteri."""
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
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


CREDENTIAL_NAME = r"(?:password|passwd|secret|api[_-]?key|token|jdbc[_-]?url)"
KEY_OR_CONNECTION = (
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:jdbc:[a-z]+:|https://[^/\s@]+:[^/\s@]+@)"
)
SIGNATURE = re.compile(rf"{KEY_OR_CONNECTION}|(?im:{CREDENTIAL_NAME}\s*[=:]\s*['\"]?\S+)")
CREDENTIAL_ASSIGNMENT = re.compile(CREDENTIAL_NAME + r"\s*([=:])\s*(?=\S)", re.I)
SENSITIVE_XML = re.compile(r"PASS(WOR)?D|PASSWD|SECRET|TOKEN|CREDENTIAL|JDBC|DBURL|USERNAME|USER_NAME", re.I)
EXCLUDED_DIRS = {
    ".git", "node_modules", "build", "dist", "target", "_next", ".next", "__pycache__",
    "logs", "secrets", "credentials",
}
ALLOWED = {".sql", ".ddl", ".pks", ".pkb", ".xml", ".jrxml", ".java", ".ts", ".tsx", ".js", ".jsx",
           ".json", ".md", ".txt", ".csv", ".py", ".docx", ".csproj", ".pdf"}
MANIFEST_NAMES = {"pyproject.toml", "go.mod", "build.gradle", "build.gradle.kts"}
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
    if suffix not in ALLOWED and name not in MANIFEST_NAMES:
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
    suffix = Path(path).suffix.casefold()
    if kind == "odi_export" and suffix == ".xml":
        from packages.compiler.odi import sanitize_odi
        text = sanitize_odi(data, only_11g=True)
    elif suffix == ".docx":
        text = _docx_text(data, limits)
        if text is None:
            return SourceFile(path, original_digest, None, "SECRET_EXCLUDED")
    elif suffix == ".pdf":
        text, status = _pdf_text(data)
        if status:
            return SourceFile(path, original_digest, None, status)
    elif suffix in {".xml", ".jrxml", ".csproj"}:
        text = sanitized_xml(data, limits)
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return SourceFile(path, original_digest, None, "ENCODING_UNSUPPORTED")
    if SIGNATURE.search(text):
        if suffix not in {".java", ".ts", ".tsx", ".js", ".jsx"} or re.search(KEY_OR_CONNECTION, text):
            return SourceFile(path, original_digest, None, "SECRET_EXCLUDED")
        from packages.compiler.credential_references import runtime_references_only
        if not runtime_references_only(text, suffix[1:], CREDENTIAL_ASSIGNMENT):
            return SourceFile(path, original_digest, None, "SECRET_EXCLUDED")
    if "\x00" in text:
        return SourceFile(path, original_digest, None, "ENCODING_UNSUPPORTED")
    return SourceFile(path, original_digest, text, "ACCEPTED")


def _docx_text(data, limits):
    document_path = "word/document.xml"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            if len(names) > 4096 or names.count(document_path) != 1:
                raise ValueError
            document = archive.getinfo(document_path)
            if (document.file_size > min(limits.file, 8 * 1024 * 1024)
                or document.file_size > max(document.compress_size, 1) * limits.ratio or document.flag_bits & 1):
                raise ValueError
            body = sanitized_xml(archive.read(document), limits)
        root = ElementTree.fromstring(body, forbid_dtd=True, forbid_entities=True, forbid_external=True)
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        content = root.find(namespace + "body")
        if root.tag != namespace + "document" or content is None:
            raise ValueError
        rows, length = [], 0
        for index, paragraph in enumerate(content.iter(namespace + "p"), 1):
            value = "".join(node.text or "" for node in paragraph.iter(namespace + "t")).strip()
            if not value:
                continue
            if SIGNATURE.search(value) or "\x00" in value:
                return None
            length += len(value)
            if len(rows) >= 4000 or length > 2_000_000:
                raise ValueError
            rows.append((index, value))
        return json.dumps(rows, ensure_ascii=False)
    except (ValueError, OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError,
            ElementTree.ParseError, DefusedXmlException):
        raise ValueError("DOCX_REJECTED") from None


def _pdf_text(data):
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("PDF_RESOURCE_LIMIT")
    environment = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
    try:
        process = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("pdf_text.py"))], input=data,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=environment,
                                 timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
        if len(process.stdout) > 4 * 1024 * 1024:
            raise ValueError("PDF_TEXT_LIMIT")
        text = process.stdout.decode()
        pages = json.loads(text)
        if not pages:
            return None, "PDF_TEXT_UNAVAILABLE"
        if any(SIGNATURE.search(page_text) for _, page_text in pages):
            return None, "SECRET_EXCLUDED"
        return text, None
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("PDF_REJECTED") from None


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
