"""İki bütçeli kurum çağrısıyla sentetik ODI embedding önizlemesi."""
import math
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from xml.etree import ElementTree as XML

from apps.management.models import EMBEDDING, Budget, ModelFault, from_environment, measured_call
from apps.management.queue import _event
from apps.management.registry import transaction, verify_project
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import Limits, inspect
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog
from packages.knowledge.vectors import EmbeddingProfile, hybrid_search, normalized, unpack_vector


PREVIEW_TASK = "embedding-preview"
QUERY_TASK = "embedding-preview-query"
BUDGET = Budget(2048, 0, 2_000_000, 2)
DIMENSIONS = 1024
SCOPE = ("catalog:read", "catalog:source.read")
LABELS = (
    "Fatura ödemelerinin tahsilat kaydına aktarılması",
    "Depodaki stok hareketlerinin güncellenmesi",
    "Müşteri iletişim bilgilerinin güncellenmesi",
)
QUERY = "Ödenen ücret hangi iş akışına kaydedilir?"
ANCHOR = "Cortex eğitim örneği: sipariş bilgisi"


def enqueue_preview(queue, principal, project, request_key):
    with transaction(queue.path) as db:
        verify_project(db, project, principal.projects)
        fingerprint = identity(project, principal.subject, PREVIEW_TASK, request_key or str(uuid4()))
        existing = db.execute("SELECT id FROM job WHERE idempotency_key=?", (fingerprint,)).fetchone()
        if existing:
            return existing[0]
        pending = db.execute(
            "SELECT id FROM job WHERE project_id=? AND created_by=? AND stage='embedding' "
            "AND status IN ('QUEUED','RUNNING','CANCELLING') ORDER BY created_at,id LIMIT 1",
            (project, principal.subject),
        ).fetchone()
        if pending:
            return pending[0]
        job, stamp = str(uuid4()), queue._time()
        db.execute(
            "INSERT INTO job (id,project_id,idempotency_key,status,stage,created_by,created_at,updated_by,updated_at) "
            "VALUES (?,?,?,'QUEUED','embedding',?,?,?,?)",
            (job, project, fingerprint, principal.subject, stamp, principal.subject, stamp),
        )
        db.executemany(
            "INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint) VALUES (?,?,?,'embedding','PENDING',?)",
            [(str(uuid4()), job, task, fingerprint) for task in (PREVIEW_TASK, QUERY_TASK)],
        )
        _event(db, job, "queued", stamp)
        return job


def read_preview(db, queue, job, projects):
    current = queue._select(db, job, projects)
    task = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key=?", (job, PREVIEW_TASK)).fetchone()
    if task is None:
        return None
    return {"status": current["status"], "error_code": current["error_code"],
            "result": parse_json(task[0]) if task[0] else None}


def vectors_from_response(body, expected_count):
    try:
        result = body["data"]
        if not isinstance(result, list) or len(result) != expected_count:
            raise ValueError
        by_index = {item["index"]: normalized(item["embedding"], DIMENSIONS) for item in result
                    if type(item["index"]) is int}
        if set(by_index) != set(range(expected_count)):
            raise ValueError
        return [by_index[index] for index in range(expected_count)]
    except (KeyError, IndexError, ValueError, TypeError, OverflowError):
        raise ModelFault("EMBEDDING_SHAPE_INVALID") from None


def _source():
    root = XML.Element("SunopsisExport")
    for index, label in enumerate(LABELS, 1):
        item = XML.SubElement(root, "Object", {"class": "SnpPop"})
        XML.SubElement(item, "Field", {"name": "IPop"}).text = str(index)
        XML.SubElement(item, "Field", {"name": "PopName"}).text = label
    file = inspect("odi-egitim.xml", XML.tostring(root, encoding="utf-8"), Limits(), kind="odi_export")
    return Source("egitim-odi", "odi_export", "odi", file.sha256, (file,), SCOPE)


def _compare(directory, project, profile, encode, query_vectors):
    path = directory / "knowledge"
    build_package(path, project, "embedding-preview", (_source(),), embedding=(profile, encode))
    query = query_vectors()
    manifest, database = open_package(path, project)
    with closing(database):
        catalog = Catalog(manifest, database, SCOPE)
        lexical, _ = catalog.search(QUERY, ["odi_mapping"], limit=3)
        combined = hybrid_search(catalog, profile, lambda _: (profile.fingerprint, query),
                                 QUERY, ["odi_mapping"], None, 3)
        if combined is None:
            raise ModelFault("PREVIEW_SEARCH_UNAVAILABLE")
        matches = database.execute(
            "SELECT e.id,e.display_name,c.title,c.body,v.vector FROM chunk_vector v JOIN chunk c ON c.id=v.chunk_id "
            "JOIN entity e ON e.id=c.entity_id"
        )
        scores = {}
        for identifier, label, title, body, blob in matches:
            vector = unpack_vector(blob, DIMENSIONS)
            similarity = math.fsum(a * b for a, b in zip(vector, query))
            scores[identifier] = {"label": label, "input": f"{title}\n{body}", "similarity": round(similarity, 5),
                                  "sample_values": [round(value, 6) for value in vector[:6]]}
        return {"model": EMBEDDING, "dimensions": DIMENSIONS, "indexed_count": len(scores), "query": QUERY,
                "lexical": [row["display_name"] for row in lexical],
                "matches": [scores[row["id"]] for row in combined[0]]}


def run_preview(queue, lease, cancelled, project, tasks):
    profile = EmbeddingProfile(identity(PREVIEW_TASK, lease.job), DIMENSIONS, "preview-title-body-v1", "gateway", 1024)
    with transaction(queue.path) as db:
        state = queue._owned(db, lease, queue._time())
        if state["status"] != "RUNNING" or tasks[PREVIEW_TASK]["status"] == "SUCCEEDED":
            return
        calls = db.execute("SELECT 1 FROM model_call WHERE task_id IN (?,?) LIMIT 1",
                           (tasks[PREVIEW_TASK]["id"], tasks[QUERY_TASK]["id"])).fetchone()
        if calls:
            db.execute("UPDATE job SET error_code='PREVIEW_NEW_RUN_REQUIRED' WHERE id=?", (lease.job,))
        else:
            db.execute("UPDATE task SET status='RUNNING',started_at=? WHERE job_id=?", (queue._time(), lease.job))
    if calls:
        raise ValueError("PREVIEW_NEW_RUN_REQUIRED")

    def call(client, task, values, code):
        if cancelled.is_set():
            raise ModelFault("MODEL_CANCELLED")
        queue.progress(lease, "embedding", code, task=task)
        return measured_call(queue, lease, task, client, EMBEDDING, "embedding", {"input": values},
                             profile.fingerprint, BUDGET, lambda body: vectors_from_response(body, len(values)))

    try:
        with from_environment("management") as management, from_environment("query") as query:
            with TemporaryDirectory(prefix="cortex-embedding-view-") as directory:
                index_anchor = ()

                def encode(values):
                    nonlocal index_anchor
                    vectors = call(management, tasks[PREVIEW_TASK]["id"], [*values, ANCHOR], "EMBEDDING_INDEX_STARTED")
                    index_anchor = vectors[-1]
                    return profile.fingerprint, vectors[:-1]

                def encode_query():
                    vector, anchor = call(query, tasks[QUERY_TASK]["id"], [QUERY, ANCHOR], "EMBEDDING_QUERY_STARTED")
                    if math.fsum(a * b for a, b in zip(index_anchor, anchor)) < 0.999:
                        raise ModelFault("PREVIEW_PROFILE_MISMATCH")
                    return vector

                result = _compare(Path(directory), project, profile, encode, encode_query)
    except (ModelFault, OSError, ValueError) as error:
        code = str(error) if isinstance(error, ModelFault) else "PREVIEW_CONFIGURATION_OR_VALIDATION_FAILED"
        with transaction(queue.path) as db:
            queue._owned(db, lease, queue._time())
            db.execute("UPDATE job SET error_code=? WHERE id=?", (code, lease.job))
        raise ValueError(code) from None
    with transaction(queue.path) as db:
        stamp = queue._time()
        if queue._owned(db, lease, stamp)["status"] != "RUNNING":
            return
        db.execute("UPDATE task SET status='SUCCEEDED',finished_at=? WHERE job_id=?", (stamp, lease.job))
        db.execute("UPDATE task SET checkpoint_json=? WHERE id=?", (canonical(result), tasks[PREVIEW_TASK]["id"]))
        db.execute("UPDATE job SET completed_units=2,total_units=2,error_code=NULL WHERE id=?", (lease.job,))
        _event(db, lease.job, "progress", stamp, code="EMBEDDING_PREVIEW_READY")
