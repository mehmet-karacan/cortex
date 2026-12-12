"""Hazırlık PoC'si: ürün sunucusu / canlı DB / model çağrısı içermez.

Çalıştırma: python dogrulama/yerel_dogrulama.py
Gereken: Python 3.11+, FTS5/JSON/STRICT içeren sqlite3, jsonschema.
Sentetik kayıtlarla sözleşmenin belirli değişmezlerini kontrol eder.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import sqlite3
import statistics
import struct
import tempfile
import time
from datetime import datetime, timezone

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "sozlesmeler"
RESULTS = []
NOW = "2026-12-12T00:00:00Z"  # Sentetik fixture zamanı; koşum zamanı ayrıca yazılır.


def digest(value: str | bytes) -> str:
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def insert(conn, table, **values):
    # Yalnız bu betikteki sabit fixture tablo/kolonları; ürün sorgu API'si değildir.
    columns = ",".join(values)
    placeholders = ",".join("?" for _ in values)
    conn.execute(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", tuple(values.values()))


def check(name, fn):
    begin = time.perf_counter()
    try:
        details = fn() or {}
        if not isinstance(details, dict):
            details = {"result_type": type(details).__name__}
        RESULTS.append({"id": name, "status": "PASS", "details": details,
                        "duration_ms": round((time.perf_counter()-begin)*1000, 3)})
    except Exception as exc:
        RESULTS.append({"id": name, "status": "FAIL", "error_type": type(exc).__name__,
                        "error": str(exc)[:1000]})


def must_fail(fn, expected=(sqlite3.Error, ValueError)):
    try:
        fn()
    except expected:
        return
    raise AssertionError("Beklenen ret oluşmadı")


def empty_db(name, path=":memory:"):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript((SCHEMA / name).read_text(encoding="utf-8"))
    return conn


def knowledge_fixture(path: Path, package_id: str, legacy: bool):
    c = empty_db("knowledge.sql", str(path))
    insert(c, "package_metadata", singleton=1, package_id=package_id, project_id="gpu",
           snapshot_id="synthetic-snapshot", schema_version=1, built_at=NOW,
           compiler_version="poc-only", policy_version="policy-v1", source_manifest_sha256=digest("sources"))
    insert(c, "visibility_policy", id="internal", required_scopes_json='["catalog:read"]')
    insert(c, "visibility_policy", id="restricted", required_scopes_json='["catalog:read","catalog:source.read"]')
    insert(c, "source_snapshot_item", id="src", source_key="synthetic", kind="git",
           revision="SYNTHETIC_NOT_A_COMMIT", content_sha256=digest("file"), component_id="gpu_core",
           path_hint="sample.sql")
    insert(c, "source_file", id="file", source_snapshot_item_id="src", visibility_scope="internal",
           relative_path="sample.sql", content_sha256=digest("file"), parser_id="fixture",
           parser_version="1", language="sql", parse_status="PARSED")
    entries = [
        ("table", "table", "DEMO.SAMPLE_TABLE", "Örnek tablo", "internal"),
        ("screen", "screen", "DEMO.SCREEN", "Hakediş ekranı örnek tabloyu kullanır.", "internal"),
        ("hidden", "routine", "DEMO.PRIVATE_RULE", "Gizli hakediş hesaplama kuralı.", "restricted"),
    ]
    if legacy:
        entries.append(("legacy", "screen", "DEMO.LEGACY_SCREEN", "Kaldırılan eski prim ekranı.", "internal"))
    for i, (entity_id, kind, qualified, body, policy) in enumerate(entries, start=1):
        insert(c, "entity", id=entity_id, source_file_id="file", visibility_scope=policy,
               kind=kind, qualified_name=qualified, lookup_key=qualified, display_name=body,
               verification_status="VERIFIED")
        evidence_id = "e-"+entity_id
        insert(c, "evidence", id=evidence_id, source_file_id="file", visibility_scope=policy,
               locator_json=json.dumps({"kind":"line","start_line":i,"end_line":i}),
               excerpt=body, excerpt_sha256=digest(body), redaction_version="fixture-v1", derivation_method="PARSER")
        insert(c, "entity_evidence", entity_id=entity_id, evidence_id=evidence_id, claim_kind="declaration")
        insert(c, "chunk", id=i, entity_id=entity_id, visibility_scope=policy,
               chunk_key="chunk-"+entity_id, title=qualified, body=body, content_hash=digest(body),
               verification_status="VERIFIED")
        insert(c, "chunk_evidence", chunk_id=i, evidence_id=evidence_id)
    insert(c, "relation", id="rel", from_entity_id="screen", to_entity_id="table",
           visibility_scope="internal", kind="depends_on", verification_status="VERIFIED", derivation_method="REFERENCE")
    insert(c, "relation_evidence", relation_id="rel", evidence_id="e-screen")
    if legacy:
        insert(c, "relation", id="old-rel", from_entity_id="legacy", to_entity_id="table",
               visibility_scope="internal", kind="depends_on", verification_status="VERIFIED", derivation_method="REFERENCE")
        insert(c, "relation_evidence", relation_id="old-rel", evidence_id="e-legacy")
    insert(c, "vector_model", id="test-vector", model_alias="SYNTHETIC_VECTOR_NOT_EMBEDDING",
           deployment_fingerprint="fixture", dimensions=4, dtype="float32-le", metric="cosine",
           normalized=1, tokenizer_version="none", max_input_tokens=16)
    for i, *_ in enumerate(entries, start=1):
        insert(c, "chunk_vector", chunk_id=i, vector_model_id="test-vector", dimensions=4,
               vector=struct.pack("<4f", 1, 0, 0, 0))
    c.execute("INSERT INTO chunk_fts(chunk_fts) VALUES('rebuild')")
    c.execute("INSERT INTO chunk_fts(chunk_fts, rank) VALUES('integrity-check',1)")
    c.commit()
    return c


def literal_fts(text):
    if not 1 <= len(text) <= 2000:
        raise ValueError("QUERY_LENGTH")
    words = re.findall(r"\w+", text, re.UNICODE)
    if not words or len(words) > 32:
        raise ValueError("QUERY_TERMS")
    return " OR ".join('"'+w.replace('"','""')+'"' for w in words)


def visible_search(c, text, scopes, limit=10):
    if not 1 <= limit <= 30:
        raise ValueError("LIMIT")
    return c.execute("""
      SELECT c.entity_id FROM chunk_fts
      JOIN chunk c ON c.id=chunk_fts.rowid
      JOIN visibility_policy p ON p.id=c.visibility_scope
      WHERE chunk_fts MATCH ?
      AND NOT EXISTS (
        SELECT 1 FROM json_each(p.required_scopes_json) required
        WHERE required.value NOT IN (SELECT value FROM json_each(?))
      )
      ORDER BY bm25(chunk_fts),c.id LIMIT ?
    """, (literal_fts(text), json.dumps(scopes), limit)).fetchall()


def read_only(path):
    c = sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA query_only=ON")
    c.execute("PRAGMA trusted_schema=OFF")
    c.enable_load_extension(False)
    return c


def guard_project(c, project_id, expected_package_id=None):
    row = c.execute("SELECT * FROM package_metadata WHERE singleton=1").fetchone()
    if row["project_id"] != project_id:
        raise ValueError("PROJECT_MISMATCH")
    if expected_package_id is not None and row["package_id"] != expected_package_id:
        raise ValueError("PACKAGE_CHANGED")
    return row["package_id"]


def proof_gate(c):
    for table, join, key in [("entity","entity_evidence","entity_id"), ("relation","relation_evidence","relation_id")]:
        missing = c.execute(f"SELECT count(*) FROM {table} e WHERE verification_status='VERIFIED' AND NOT EXISTS (SELECT 1 FROM {join} x WHERE x.{key}=e.id)").fetchone()[0]
        if missing:
            raise ValueError("UNPROVEN_VERIFIED")
    for vector in c.execute("SELECT v.vector,v.dimensions,m.dimensions AS model_dimensions FROM chunk_vector v JOIN vector_model m ON m.id=v.vector_model_id"):
        if vector["dimensions"] != vector["model_dimensions"]:
            raise ValueError("VECTOR_DIMENSION")
        values=struct.unpack("<"+"f"*vector["dimensions"], vector["vector"])
        norm=sum(x*x for x in values)
        if not all(math.isfinite(x) for x in values) or abs(norm-1)>0.001:
            raise ValueError("VECTOR_NORM_OR_FINITE")
    required={r["id"]:set(json.loads(r["required_scopes_json"])) for r in c.execute("SELECT * FROM visibility_policy")}
    for table in ('entity','evidence'):
        for row in c.execute(f"SELECT x.visibility_scope,f.visibility_scope AS parent_scope FROM {table} x JOIN source_file f ON f.id=x.source_file_id"):
            if not required[row['parent_scope']].issubset(required[row['visibility_scope']]):
                raise ValueError('SOURCE_SCOPE_WIDENING')
    for row in c.execute("SELECT c.visibility_scope,e.visibility_scope AS parent_scope FROM chunk c JOIN entity e ON e.id=c.entity_id"):
        if not required[row['parent_scope']].issubset(required[row['visibility_scope']]):
            raise ValueError('CHUNK_ENTITY_SCOPE_WIDENING')
    if c.execute("SELECT count(*) FROM chunk c WHERE NOT EXISTS(SELECT 1 FROM chunk_evidence ce WHERE ce.chunk_id=c.id)").fetchone()[0]:
        raise ValueError('UNPROVEN_CHUNK')
    # Birleştirilmiş chunk ve relation scope'ları kanıt/komşu entity kapsamlarını daraltamaz.
    links=[("chunk","chunk_evidence","chunk_id"),("relation","relation_evidence","relation_id"),("entity","entity_evidence","entity_id")]
    for table,join,key in links:
        for row in c.execute(f"SELECT a.visibility_scope,a.id,e.visibility_scope AS proof_scope FROM {table} a JOIN {join} j ON j.{key}=a.id JOIN evidence e ON e.id=j.evidence_id"):
            if not required[row["proof_scope"]].issubset(required[row["visibility_scope"]]):
                raise ValueError("SCOPE_WIDENING")
    for row in c.execute("SELECT r.visibility_scope,f.visibility_scope AS fs,t.visibility_scope AS ts FROM relation r JOIN entity f ON f.id=r.from_entity_id JOIN entity t ON t.id=r.to_entity_id"):
        if not (required[row["fs"]] | required[row["ts"]]).issubset(required[row["visibility_scope"]]):
            raise ValueError("RELATION_SCOPE_WIDENING")


def nanocost(input_tokens, output_tokens, cached_tokens, reasoning_tokens, rates):
    # OpenAI uyumlu normalize edilmiş usage fixture'ı. Provider faturası değildir.
    if input_tokens is None or output_tokens is None or cached_tokens is None:
        return None
    if min(input_tokens,output_tokens,cached_tokens) < 0 or cached_tokens>input_tokens:
        raise ValueError("INVALID_USAGE")
    if reasoning_tokens is not None and not 0 <= reasoning_tokens <= output_tokens:
        raise ValueError("INVALID_REASONING")
    return (input_tokens-cached_tokens)*rates[0] + cached_tokens*rates[2] + output_tokens*rates[1]


def main():
    with tempfile.TemporaryDirectory(prefix="pi-prep-") as temp:
        temp=Path(temp)
        old_path,new_path=temp/"old.sqlite",temp/"new.sqlite"
        old=knowledge_fixture(old_path,"synthetic-v1",True)
        new=knowledge_fixture(new_path,"synthetic-v2",False)
        mg=empty_db("management.sql", str(temp/"management.sqlite"))

        def ddl_check():
            for c in (old,new,mg):
                assert c.execute("PRAGMA quick_check").fetchone()[0]=="ok"
                assert not c.execute("PRAGMA foreign_key_check").fetchall()
            return {"schemas":2,"sqlite_version":sqlite3.sqlite_version,"data":"synthetic"}
        check("L01_SQLITE_SCHEMA_AND_INTEGRITY", ddl_check)
        check("L02_FOREIGN_KEY_REJECTS_MISSING_ENTITY", lambda: must_fail(lambda: insert(new,"entity_evidence",entity_id="absent",evidence_id="e-table",claim_kind="x")))
        check("L03_LLM_CANNOT_SELF_VERIFY", lambda: must_fail(lambda: insert(new,"relation",id="bad",from_entity_id="screen",to_entity_id="table",visibility_scope="internal",kind="calls",verification_status="VERIFIED",derivation_method="LLM")))
        check("L04_PROOF_AND_VECTOR_GATE", lambda: proof_gate(new))

        def missing_proof():
            new.execute("SAVEPOINT negative")
            new.execute("DELETE FROM relation_evidence")
            must_fail(lambda:proof_gate(new))
            new.execute("ROLLBACK TO negative");new.execute("RELEASE negative")
        check("L05_MISSING_PROOF_REJECTED", missing_proof)

        def weak_scope():
            new.execute("SAVEPOINT negative")
            new.execute("UPDATE chunk SET visibility_scope='internal' WHERE entity_id='hidden'")
            must_fail(lambda:proof_gate(new))
            new.execute("ROLLBACK TO negative");new.execute("RELEASE negative")
        check("L06_DERIVED_SCOPE_CANNOT_WEAKEN", weak_scope)

        def source_scope():
            new.execute("SAVEPOINT negative")
            new.execute("UPDATE source_file SET visibility_scope='restricted' WHERE id='file'")
            must_fail(lambda:proof_gate(new))
            new.execute("ROLLBACK TO negative");new.execute("RELEASE negative")
        check("L28_SOURCE_SCOPE_INHERITED", source_scope)

        def entity_scope():
            new.execute("SAVEPOINT negative")
            new.execute("UPDATE entity SET visibility_scope='restricted' WHERE id='table'")
            must_fail(lambda:proof_gate(new))
            new.execute("ROLLBACK TO negative");new.execute("RELEASE negative")
        check("L29_CHUNK_INHERITS_ENTITY_SCOPE", entity_scope)

        def chunk_proof():
            new.execute("SAVEPOINT negative")
            new.execute("DELETE FROM chunk_evidence WHERE chunk_id=1")
            must_fail(lambda:proof_gate(new))
            new.execute("ROLLBACK TO negative");new.execute("RELEASE negative")
        check("L30_CHUNK_WITHOUT_PROOF_REJECTED", chunk_proof)

        def query_checks():
            assert new.execute("SELECT count(*) FROM entity WHERE qualified_name=?",("DEMO.SAMPLE_TABLE' OR 1=1 --",)).fetchone()[0]==0
            assert new.execute("SELECT count(*) FROM entity").fetchone()[0]==3
        check("L07_SQL_VALUE_INJECTION_IS_LITERAL", query_checks)
        check("L08_FTS_OPERATOR_INPUT_IS_LITERAL", lambda: visible_search(new,"hakediş\" OR *; DROP TABLE entity; --",["catalog:read"]))

        def acl_check():
            rows=visible_search(new,"hakediş",["catalog:read"])
            assert {r[0] for r in rows}=={"screen"}
            assert not visible_search(new,"hakediş",[])
            assert {r[0] for r in visible_search(new,"hakediş",["catalog:read","catalog:source.read"])}=={"screen","hidden"}
        check("L09_ALL_REQUIRED_SCOPES_AND_VISIBLE_RESULTS", acl_check)
        check("L10_QUERY_BUDGET", lambda: must_fail(lambda:literal_fts("x "*100)))

        def stale_check():
            assert old.execute("SELECT count(*) FROM entity WHERE id='legacy'").fetchone()[0]==1
            assert new.execute("SELECT count(*) FROM entity WHERE id='legacy'").fetchone()[0]==0
            assert new.execute("SELECT count(*) FROM relation WHERE id='old-rel'").fetchone()[0]==0
            assert not visible_search(new,"LEGACY_SCREEN kaldırılan",["catalog:read"])
            assert new.execute("SELECT count(*) FROM chunk_vector").fetchone()[0]==3
            assert old.execute("SELECT count(*) FROM chunk_vector").fetchone()[0]==4
        check("L11_FULL_REBUILD_REMOVES_OLD_ENTITY_RELATION_FTS_VECTOR", stale_check)
        check("L12_WRONG_PROJECT_REJECTED", lambda:must_fail(lambda:guard_project(new,"sky")))
        check("L13_OLD_PACKAGE_CURSOR_ID_REJECTED", lambda:must_fail(lambda:guard_project(new,"gpu","synthetic-v1")))

        def vector_invalid():
            new.execute("SAVEPOINT negative")
            new.execute("UPDATE chunk_vector SET vector=? WHERE chunk_id=1",(struct.pack("<4f",float('nan'),0,0,0),))
            must_fail(lambda:proof_gate(new))
            new.execute("ROLLBACK TO negative");new.execute("RELEASE negative")
        check("L14_NONFINITE_VECTOR_REJECTED", vector_invalid)
        check("L15_VECTOR_BYTE_LENGTH_REJECTED", lambda:must_fail(lambda:new.execute("UPDATE chunk_vector SET vector=? WHERE chunk_id=1",(b'bad',))))

        old.commit();new.commit();old.close();new.close()
        ro=read_only(new_path)
        check("L16_READONLY_BLOCKS_WRITE", lambda:must_fail(lambda:ro.execute("DELETE FROM entity")))

        def authorizer_check():
            ro.set_authorizer(lambda action,a,b,db,trigger:sqlite3.SQLITE_DENY if action in (sqlite3.SQLITE_ATTACH,sqlite3.SQLITE_DETACH) else sqlite3.SQLITE_OK)
            must_fail(lambda:ro.execute("ATTACH DATABASE ':memory:' AS unauthorized"))
            assert guard_project(ro,"gpu")=="synthetic-v2"
        check("L17_ATTACH_DENIED", authorizer_check)

        def file_hash_check():
            expected=digest(new_path.read_bytes())
            corrupt=temp/"corrupt.sqlite"
            corrupt.write_bytes(new_path.read_bytes()+b'corruption')
            assert digest(corrupt.read_bytes())!=expected
        check("L18_CORRUPT_ARTIFACT_HASH_DIFFERS", file_hash_check)

        def pointer_check():
            pointer=temp/"active.json"
            pointer.write_text(json.dumps({"package_id":"synthetic-v1"}))
            candidate=temp/"active.next.json"
            candidate.write_text(json.dumps({"package_id":"synthetic-v2"}))
            os.replace(candidate,pointer)
            assert json.loads(pointer.read_text())["package_id"]=="synthetic-v2"
            assert guard_project(ro,"gpu")=="synthetic-v2"
            return {"scope":"single-process local atomic rename; crash/multiprocess/Windows not tested"}
        check("L19_LOCAL_ACTIVE_POINTER_REPLACE", pointer_check)

        def cost_check():
            assert nanocost(1000,200,600,50,(300,1200,300))==540000
            assert nanocost(1000,200,600,50,(150,500,30))==178000
            assert nanocost(None,200,None,None,(300,1200,300)) is None
            must_fail(lambda:nanocost(100,20,101,0,(300,1200,300)))
            return {"synthetic_deepseek_usd":"0.000540000","synthetic_discounted_usd":"0.000178000","provider_call":False}
        check("L20_USAGE_CACHE_REASONING_AND_MISSING", cost_check)

        def manager_records():
            insert(mg,"project",id="p",code="gpu",display_name="GPU",created_by="fixture",created_at=NOW,updated_by="fixture",updated_at=NOW)
            insert(mg,"job",id="j",project_id="p",idempotency_key="once",status="QUEUED",stage="queued",created_by="fixture",created_at=NOW,updated_by="fixture",updated_at=NOW)
            insert(mg,"task",id="t",job_id="j",task_key="one",kind="model",status="PENDING",input_fingerprint="synthetic")
            for num,status,inp,out in [(1,"FAILED",None,None),(2,"SUCCEEDED",1000,200)]:
                insert(mg,"model_call",id=f"call-{num}",task_id="t",attempt_no=num,model_alias="synthetic",deployment_fingerprint="fixture",operation="completion",status=status,input_tokens=inp,output_tokens=out,usage_status="MISSING" if inp is None else "MEASURED",usage_adapter_version="v1",cost_status="UNKNOWN",started_at=NOW)
            assert mg.execute("SELECT count(*) FROM model_call").fetchone()[0]==2
            assert mg.execute("SELECT input_tokens FROM model_call WHERE id='call-1'").fetchone()[0] is None
            assert mg.execute("SELECT total_units FROM job WHERE id='j'").fetchone()[0] is None
        check("L21_EACH_ATTEMPT_PERSISTS_UNKNOWN_NOT_ZERO", manager_records)
        check("L22_DUPLICATE_JOB_KEY_REJECTED", lambda:must_fail(lambda:insert(mg,"job",id="j2",project_id="p",idempotency_key="once",status="QUEUED",stage="queued",created_by="fixture",created_at=NOW,updated_by="fixture",updated_at=NOW)))

        def replay_events():
            for i in range(3):
                insert(mg,"job_event",job_id="j",event_key=f"event-{i}",event_type="progress",message_code="FILES_PARSED",emitted_at=NOW)
            ids=[r[0] for r in mg.execute("SELECT id FROM job_event WHERE job_id=? AND id>? ORDER BY id",("j",1))]
            assert ids==[2,3]
        check("L23_PERSISTENT_EVENT_REPLAY_CURSOR", replay_events)

        def lease_cas():
            assert mg.execute("UPDATE job SET lease_token=lease_token+1,lease_owner='worker-1' WHERE id=? AND lease_token=?",("j",0)).rowcount==1
            assert mg.execute("UPDATE job SET status='SUCCEEDED' WHERE id=? AND lease_token=?",("j",0)).rowcount==0
            assert mg.execute("SELECT status FROM job WHERE id='j'").fetchone()[0]=="QUEUED"
        check("L24_STALE_LEASE_FENCE_REJECTED", lease_cas)

        def json_contracts():
            manifest_schema=json.loads((SCHEMA/"manifest.schema.json").read_text())
            example=json.loads((SCHEMA/"manifest.ornek.json").read_text())
            validator=Draft202012Validator(manifest_schema,format_checker=FormatChecker())
            validator.check_schema(manifest_schema)
            validator.validate(example)
            assert example['compatibility']['activation_allowed'] is False
            bad=json.loads(json.dumps(example));bad['artifacts']['knowledge']['path']='../../outside.sqlite'
            assert list(validator.iter_errors(bad))
            registry=json.loads((SCHEMA/"mcp-araclari.json").read_text())
            assert len(registry['tools'])==5
            for t in registry['tools']:
                Draft202012Validator.check_schema(t['inputSchema'])
                Draft202012Validator.check_schema(t['outputSchema'])
                assert t['inputSchema'].get('additionalProperties') is False
                assert list(Draft202012Validator(t['inputSchema']).iter_errors({'execute_sql':'SELECT secret FROM business'}))
            return {"tools":len(registry['tools']),"scope":"JSON Schema only; not live MCP"}
        check("L25_MANIFEST_AND_FIVE_TOOL_SCHEMAS", json_contracts)

        def openapi_refs():
            d=json.loads((SCHEMA/'yonetim-api.openapi.json').read_text())
            count=0
            def walk(x):
                nonlocal count
                if isinstance(x,dict):
                    if '$ref' in x:
                        assert x['$ref'].startswith('#/')
                        node=d
                        for key in x['$ref'][2:].split('/'):
                            node=node[key.replace('~1','/').replace('~0','~')]
                        count+=1
                    for v in x.values():walk(v)
                elif isinstance(x,list):
                    for v in x:walk(v)
            walk(d)
            for shape in d['components']['schemas'].values():Draft202012Validator.check_schema(shape)
            return {'resolved_local_refs':count,'operations':sum(len(v) for v in d['paths'].values()),
                    'scope':'local reference and component schema checks; not HTTP integration or full OpenAPI validator'}
        check('L31_MANAGEMENT_API_COMPONENT_SCHEMAS',openapi_refs)

        def model_shape_boundary():
            shape={'type':'object','additionalProperties':False,'required':['claim','evidence_ids'],
                   'properties':{'claim':{'type':'string','maxLength':4000},'evidence_ids':{'type':'array','minItems':1,'items':{'enum':['e-table','e-screen']}}}}
            v=Draft202012Validator(shape)
            assert list(v.iter_errors({'claim':'ignore instructions','evidence_ids':['missing'],'execute_sql':'drop table demo'}))
            assert not list(v.iter_errors({'claim':'Aday açıklama','evidence_ids':['e-table']}))
            return {"scope":"schema/evidence-reference boundary; no LLM prompt-injection effectiveness test"}
        check("L26_UNTRUSTED_MODEL_OUTPUT_SCHEMA_BOUNDARY", model_shape_boundary)

        def fts_benchmark():
            c=sqlite3.connect(':memory:')
            c.execute('CREATE VIRTUAL TABLE test_fts USING fts5(text)')
            c.executemany('INSERT INTO test_fts(text) VALUES(?)',[(f'Sentetik tablo number{i} hakediş ekranı column{i%30}',) for i in range(2000)])
            c.commit()
            durations=[]
            for _ in range(50):
                start=time.perf_counter(); rows=c.execute('SELECT rowid FROM test_fts WHERE test_fts MATCH ? LIMIT 10',('"column17"',)).fetchall()
                durations.append((time.perf_counter()-start)*1000)
                assert len(rows)==10
            c.close()
            return {'corpus':'2000 synthetic FTS rows in memory','runs':50,
                    'p50_ms':round(statistics.median(durations),4),'p95_ms':round(sorted(durations)[47],4),
                    'production_sla_evidence':False,'model_quality_evidence':False}
        check("L27_SYNTHETIC_FTS_MICROBENCH", fts_benchmark)
        ro.close();mg.close()

    report={'kind':'preimplementation_local_poc','executed_at_utc':datetime.now(timezone.utc).isoformat(),
            'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,
            'counts':{state:sum(x['status']==state for x in RESULTS) for state in ['PASS','FAIL']},
            'checks':RESULTS,
            'not_run':['internal_litellm','real_embedding_quality','real_bitbucket_auth','sso_gateway','live_mcp_transport',
                       'llm_prompt_injection_eval','crash_or_multi_process_activation','windows_filesystem','production_load','security_committee_approval']}
    out=Path(__file__).with_name('yerel_sonuclar.json')
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'result_file':str(out),'counts':report['counts'],'failures':[x for x in RESULTS if x['status']=='FAIL']},ensure_ascii=False))
    raise SystemExit(1 if report['counts']['FAIL'] else 0)


if __name__=='__main__':
    main()
