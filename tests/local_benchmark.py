"""Sentetik GPU/SKY exact ve bir adım grafik ölçümü."""
import json
import sqlite3
import statistics
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from packages.compiler.build import build_package
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog
from tests.test_t08 import ddl_source


def benchmark():
    exact_times, graph_times, found = [], [], 0
    for project in ("gpu", "sky"):
        schema = project.upper()
        expected = [f"{schema}.TEST_TABLE_{index:02}" for index in range(1, 13)]
        sources = tuple(ddl_source(f"CREATE TABLE {name} (ID NUMBER);", key=f"ddl-{index:02}")
                        for index, name in enumerate(expected, start=1))
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "package"
            build_package(path, project, "synthetic-benchmark", sources)
            manifest, connection = open_package(path, project)
            with closing(connection):
                catalog = Catalog(manifest, connection, {"catalog:read"})
                for name in expected:
                    started = time.perf_counter_ns()
                    rows, _ = catalog.search(name, ["table"], None, 10)
                    exact_times.append((time.perf_counter_ns() - started) / 1e6)
                    if not rows or rows[0]["qualified_name"] != name:
                        continue
                    found += 1
                    identifier = rows[0]["id"]
                    evidence = catalog.entity_evidence(identifier, 1)
                    assert len(evidence) == 1 and catalog.evidence([evidence[0][0]])
                    started = time.perf_counter_ns()
                    graph = catalog.relations(identifier, "outgoing", 1, ["VERIFIED"], None, 10)
                    graph_times.append((time.perf_counter_ns() - started) / 1e6)
                    assert len(graph[1]) == 1 and graph[1][0]["kind"] == "contains"
    assert found == 24
    return dict(
        corpus="synthetic GPU/SKY DDL, 12 cases per project",
        surface="local SQLite fixed queries, excludes HTTP and model",
        python=sys.version.split(" ")[0], sqlite=sqlite3.sqlite_version,
        exact_queries=len(exact_times), exact_top1=found, evidence_id_checks=found,
        graph_queries=len(graph_times),
        exact_p95_ms=round(statistics.quantiles(exact_times, n=20, method="inclusive")[18], 3),
        graph_p95_ms=round(statistics.quantiles(graph_times, n=20, method="inclusive")[18], 3),
    )


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
