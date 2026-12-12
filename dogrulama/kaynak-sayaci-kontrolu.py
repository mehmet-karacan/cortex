#!/usr/bin/env python3
"""Reproduce six preparation-inspector checks; no application or model calls."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import tempfile


def main() -> int:
    base = Path(__file__).resolve().parent
    args_parser = argparse.ArgumentParser(description=__doc__)
    args_parser.add_argument("--output", type=Path, default=base / "kaynak-sayaci-sonuclari.json")
    args = args_parser.parse_args()
    inspect_odi = runpy.run_path(str(base / "kaynak_incele.py"))["inspect_odi"]
    checks = []

    def check(identifier, description, assertion):
        try:
            assertion()
            checks.append({"id": identifier, "description_tr": description, "status": "PASS"})
        except Exception as error:
            checks.append({"id": identifier, "description_tr": description, "status": "FAIL", "error_type": type(error).__name__})

    def require(condition):
        if not condition:
            raise AssertionError("CHECK_FAILED")

    with tempfile.TemporaryDirectory(prefix="pi_odi_check_") as temp:
        fixture = Path(temp) / "fixture.xml"
        fixture.write_text(
            '<SunopsisExport>'
            '<Object class="com.sunopsis.dwg.dbobj.SnpTable">'
            '<Field name="ITable" type="java.lang.Number">1</Field>'
            '<Field name="IMod" type="java.lang.Number">2</Field>'
            '<Field name="Pass" type="java.lang.String">SyntheticSecretSentinel</Field>'
            '</Object>'
            '<Object class="com.sunopsis.dwg.dbobj.SnpCol">'
            '<Field name="ICol" type="java.lang.Number">3</Field>'
            '<Field name="ITable" type="java.lang.Number">1</Field>'
            '</Object></SunopsisExport>', encoding="utf-8")
        output = inspect_odi(fixture)
        references = {item["rule"]: item for item in output["reference_checks"]}
        check("SRC01", "Sentetik XML nesne ve alan sayımı", lambda: require(output["object_count"] == 2 and output["field_count"] == 5))
        check("SRC02", "Çözülen ve eksik sayısal referans ayrımı", lambda: require(
            references["SnpCol.ITable -> SnpTable.ITable"]["resolved_unique"] == 1
            and references["SnpTable.IMod -> SnpModel.IMod"]["unresolved"] == 1))
        check("SRC03", "Sentetik hassas alan değerinin rapora girmemesi", lambda: require("SyntheticSecretSentinel" not in json.dumps(output)))
        fixture.write_text('<!DOCTYPE x [<!ENTITY probe "SyntheticEntity">]><SunopsisExport>&probe;</SunopsisExport>', encoding="utf-8")

        def dtd_rejected():
            try:
                inspect_odi(fixture)
            except ValueError as error:
                require(str(error) == "XML_DTD_OR_ENTITY_REJECTED")
            else:
                require(False)

        check("SRC04", "DTD/entity bildiriminin reddi", dtd_rejected)

    report = json.loads((base / "kaynak_envanteri.json").read_text(encoding="utf-8"))
    check("SRC05", "Belgelenen gerçek corpus sayılarının makine raporuyla eşliği", lambda: require(
        len(report["odi"]["primary_key_checks"]) == 27
        and len(report["odi"]["reference_checks"]) == 38
        and report["odi"]["object_count"] == 41442
        and report["odi"]["field_count"] == 676786
        and report["odi"]["class_count"] == 54
        and sum(item["file_count"] for item in report["repositories"]) == 24406))
    seeds = [json.loads(line) for line in (base / "odi-dogrulama-tohumlari.jsonl").read_text(encoding="utf-8").splitlines()]
    check("SRC06", "Altı gerçek XML tohumunun kaynak hash ve test statüleri", lambda: require(
        len(seeds) == 6 and all(seed["source_sha256"] == report["odi"]["sha256"]
        and seed["machine_verified"] is True
        and seed["model_response_tested"] is False
        and seed["business_semantics_verified"] is False for seed in seeds)))

    result = {
        "suite": "source_inspector_preparation_checks_v1",
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "scope_tr": "Hazırlık sayacının sentetik XML güvenliği ve mevcut envanter/tohum etiket tutarlılığı. Ürün veya gerçek model kabul testi değildir.",
        "real_corpus_reparsed_by_this_suite": False,
        "model_calls": 0,
        "product_validated": False,
        "passed": sum(item["status"] == "PASS" for item in checks),
        "failed": sum(item["status"] == "FAIL" for item in checks),
        "checks": checks,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": result["passed"], "failed": result["failed"], "model_calls": 0}, ensure_ascii=False))
    return int(result["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
