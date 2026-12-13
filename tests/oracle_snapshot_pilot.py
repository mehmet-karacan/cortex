"""Yerel ve commit'e sabit DDL snapshot örneklerini içerik yazdırmadan karşılaştırır."""
import argparse
from pathlib import PurePosixPath
import subprocess

from apps.management.oracle_metadata import _definition
from packages.compiler.oracle import analyze_ddl, analyze_dependencies
from packages.contracts import parse_json


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args])


def semantics(analysis):
    assert all("line_start" in entity.proof.locator for entity in analysis.entities)
    return ({entity.key for entity in analysis.entities}, {(ref.origin, ref.target, ref.kind) for ref in analysis.relations})


def validate(root, revision, schema_dir):
    members = git(root, "ls-tree", "-r", "--name-only", revision, "--", schema_dir).decode().splitlines()
    manifest = parse_json(git(root, "show", f"{revision}:{schema_dir}/_manifest.json"))
    assert manifest["object_count"] >= 4
    counts = {}
    for group, suffix in (("tables", "/ddl.sql"), ("packages", "/spec.sql"), ("packages", "/body.sql")):
        for member in (name for name in members if name.startswith(f"{schema_dir}/{group}/") and name.endswith(suffix)):
            try:
                text = git(root, "show", f"{revision}:{member}").decode("utf-8-sig")
            except UnicodeError:
                continue
            existing = analyze_ddl(text)
            if not existing.entities:
                continue
            # SQL*Plus ayıracı mevcut dosyadadır. GET_DDL aynı tek birimi ayıraçsız verir.
            content = text.replace("\r\n", "\n").rstrip().removesuffix("\n/").rstrip("\n") + "\n"
            result = _definition("oracle-live/fixture/ddl.sql", content)
            if result.text is None:
                continue
            actual = semantics(analyze_ddl(result.text, structural_metadata=True))
            original = semantics(existing)
            assert original[0] <= actual[0] and original[1] <= actual[1]
            counts[suffix] = (len(original[0]), len(actual[0]), len(actual[1]))
            break
        assert suffix in counts, f"Okunabilir {group}/{suffix} örneği bulunamadı"
    dependencies = []
    for member in (name for name in members if name.endswith("/dependencies.json")):
        data = git(root, "show", f"{revision}:{member}").decode("utf-8-sig")
        parsed = analyze_dependencies(data)
        if parsed.relations:
            dependencies = [relation for relation in parsed.relations if relation.kind == "depends_on"]
            assert dependencies and all("json_pointer" in row.proof.locator for row in dependencies)
            assert PurePosixPath(member).name == "dependencies.json"
            break
    assert dependencies
    print(f"{revision[:12]} 3 DDL/PLSQL birimi, eski/yeni nesne ve yeni ilişki sayıları {counts}, sözlük ilişkisi {len(dependencies)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("revision")
    parser.add_argument("schema_directory")
    args = parser.parse_args()
    validate(args.repository, args.revision, args.schema_directory)
