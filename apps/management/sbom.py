"""Yönetim ortamında doğrulanan sabit bağımlılıkların CycloneDX kaydı."""

import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def installed_sbom():
    requirements = Path(__file__).with_name("requirements.txt").read_text(encoding="utf-8")
    components = []
    for line in requirements.splitlines():
        definition = line.strip()
        if not definition or definition.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+-]+)", definition)
        if not match:
            return None
        name, pinned = match.groups()
        try:
            if version(name) != pinned:
                return None
        except PackageNotFoundError:
            return None
        package = re.sub(r"[-_.]+", "-", name).lower()
        purl = f"pkg:pypi/{package}@{pinned}"
        components.append({"type": "library", "name": package, "version": pinned, "bom-ref": purl, "purl": purl})
    return {"$schema": "https://cyclonedx.org/schema/bom-1.4.schema.json", "bomFormat": "CycloneDX", "specVersion": "1.4",
            "version": 1, "components": sorted(components, key=lambda component: component["name"])}
