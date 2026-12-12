import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from packages.contracts import read_contract
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import file_digest


def create_fixture(directory: Path):
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "knowledge.sqlite"
    create_database(path, "knowledge")
    manifest = read_contract("manifest.ornek.json")
    manifest["provenance"]["compiler_version"] = "TEST_FIXTURE_ONLY"
    with closing(sqlite3.connect(path)) as database, database:
        database.execute("PRAGMA foreign_keys=ON")
        metadata = (
            manifest["package_id"], manifest["project_id"], manifest["source_snapshot"]["snapshot_id"],
            manifest["built_at"], manifest["provenance"]["compiler_version"],
            manifest["security"]["policy_version"], manifest["provenance"]["source_manifest_sha256"],
        )
        database.execute("INSERT INTO package_metadata VALUES (1,?,?,?,1,?,?,?,?)", metadata)
        database.executemany(
            "INSERT INTO visibility_policy VALUES (?,?)",
            [(p["id"], json.dumps(p["requires_all"])) for p in manifest["security"]["visibility_policies"]],
        )
        for item in manifest["source_snapshot"]["items"]:
            database.execute(
                "INSERT INTO source_snapshot_item VALUES (?,?,?,?,?,?,?,?)",
                (item["source_key"], item["source_key"], item["kind"], item["revision"],
                 item["content_sha256"], item["component_id"], "fixture", item["deployment_marker"]),
            )
    manifest["artifacts"]["knowledge"].update(sha256=file_digest(path), bytes=path.stat().st_size)
    (directory / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sentetik ve etkinleştirilemeyen test paketi üretir.")
    parser.add_argument("directory", type=Path)
    create_fixture(parser.parse_args().directory)
