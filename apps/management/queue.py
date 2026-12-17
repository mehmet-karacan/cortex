import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from apps.management.registry import transaction, verify_project


MESSAGES = {
    "queued": "İş sıraya alındı.",
    "started": "Worker işi aldı.",
    "progress": "Doğrulanan iş birimi kaydedildi.",
    "model_started": "Model çağrısı başladı.",
    "model_finished": "Model çağrısı sonuçlandı.",
    "warning": "İptal isteği kaydedildi.",
    "failed": "İş tamamlanamadı.",
    "cancelled": "İş iptal edildi.",
    "completed": "İş tamamlandı.",
    "interrupted": "Worker bağlantısı kesildi.",
}
PROGRESS_MESSAGES = {
    "SOURCE_STARTED": "Kaynak alınıyor ve dosyalar kontrol ediliyor.",
    "SOURCE_UNAVAILABLE": "Kaynak alınamadı. Diğer kaynaklar kontrol ediliyor.",
    "INCREMENTAL_NO_CHANGE": "Kaynak değişikliği yok. Yeni paket oluşturulmadı.",
    "ORACLE_OBJECTS_ACQUIRED": "Oracle nesneleri ve edinim sonuçları kaydedildi.",
    "SOURCE_READY": "Kaynak dosyaları envantere alındı.",
    "MODEL_CACHE_REUSED": "Doğrulanmış model görevi yeniden kullanıldı.",
    "SNAPSHOT_READY": "Kaynakların sabit kopyası hazır.",
    "BUILD_PHASE": "Derleme aşaması güncellendi.",
    "PARSE_STARTED": "Kaynaklar ayrıştırılıyor ve kanıtlar çıkarılıyor.",
    "RESOLUTION_STARTED": "Proje kaynaklarındaki nesne bağlantıları çözümleniyor.",
    "ANALYSIS_PLANNED": "Seçili kaynakların analiz iş paketleri hazır.",
    "ANALYSIS_ACCOUNTED": "Analiz birimlerinin tamamlanan, açık ve engelli sonuçları kaydedildi.",
    "INDEX_STARTED": "Metin arama indeksi oluşturuluyor.",
    "VECTOR_INDEX_PLANNED": "İndekslenecek kanıt grupları belirlendi.",
    "VECTOR_CACHE_REUSED": "Aynı kanıt ve model sürümünün vektörleri yeniden kullanıldı.",
    "VALIDATION_STARTED": "Paket bütünlüğü ve kanıt bağlantıları doğrulanıyor.",
    "PACKAGE_READY": "Aday bilgi paketi kaydedildi.",
    "EMBEDDING_INDEX_STARTED": "Sentetik ODI kanıtları Embedding-IT ile vektöre çevriliyor.",
    "EMBEDDING_QUERY_STARTED": "Sorgu vektörü üretiliyor ve arama sonuçları karşılaştırılıyor.",
    "EMBEDDING_PREVIEW_READY": "Boyut, vektör örneği ve arama sonuçları hazır.",
}


@dataclass(frozen=True)
class Lease:
    job: str
    owner: str
    token: int


def _event(db, job, event, stamp, task=None, *, code=None, details=None):
    state = db.execute("SELECT completed_units,total_units,stage,status FROM job WHERE id=?", (job,)).fetchone()
    db.execute(
        "INSERT INTO job_event (job_id,event_key,task_id,event_type,message_code,safe_params_json,emitted_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (job, str(uuid4()), task, event, code or event.upper(), json.dumps(dict(state) | (details or {})), stamp),
    )


def job_key(project, snapshot, config, mode):
    return hashlib.sha256(json.dumps([project, snapshot, config, mode]).encode()).hexdigest()


class Queue:
    def __init__(self, path, clock=lambda: datetime.now(UTC)):
        self.path = path
        self.clock = clock

    def _time(self, delta=0):
        return (self.clock() + timedelta(seconds=delta)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def enqueue(self, project, snapshot, actor, project_codes, mode="normal"):
        if mode not in {"normal", "full_reference"}:
            raise ValueError("BUILD_MODE_INVALID")
        with transaction(self.path) as db:
            verify_project(db, project, project_codes)
            frozen = db.execute(
                "SELECT config_sha256 FROM source_snapshot WHERE id=? AND project_id=?", (snapshot, project)
            ).fetchone()
            if frozen is None:
                raise PermissionError("SNAPSHOT_SCOPE_MISMATCH")
            key = job_key(project, snapshot, frozen[0], mode)
            current = db.execute("SELECT id FROM job WHERE idempotency_key=?", (key,)).fetchone()
            if current:
                return current[0]
            job, stamp = str(uuid4()), self._time()
            db.execute(
                "INSERT INTO job (id,project_id,source_snapshot_id,idempotency_key,status,stage,"
                "created_by,created_at,updated_by,updated_at) VALUES (?,?,?,?,'QUEUED','snapshot',?,?,?,?)",
                (job, project, snapshot, key, actor, stamp, actor, stamp),
            )
            _event(db, job, "queued", stamp)
            return job

    def claim(self, owner, duration=60):
        if not 1 <= duration <= 600:
            raise ValueError("LEASE_DURATION_INVALID")
        with transaction(self.path) as db:
            stamp = self._time()
            expired = db.execute(
                "SELECT id,status FROM job WHERE status IN ('RUNNING','CANCELLING') AND lease_expires_at<=?", (stamp,)
            ).fetchall()
            for job, status in expired:
                final = "CANCELLED" if status == "CANCELLING" else "INTERRUPTED"
                db.execute(
                    "UPDATE job SET status=?,lease_owner=NULL,lease_expires_at=NULL,updated_at=? WHERE id=?",
                    (final, stamp, job),
                )
                db.execute(
                    "UPDATE model_call SET status='OUTCOME_UNKNOWN',finished_at=? WHERE status='STARTED' "
                    "AND task_id IN (SELECT id FROM task WHERE job_id=?)", (stamp, job),
                )
                _event(db, job, final.lower(), stamp)
            if db.execute("SELECT 1 FROM job WHERE status IN ('RUNNING','CANCELLING')").fetchone():
                return None
            candidate = db.execute(
                "SELECT id,lease_token FROM job WHERE status='QUEUED' ORDER BY created_at,id LIMIT 1"
            ).fetchone()
            if candidate is None:
                return None
            lease = Lease(candidate[0], owner, candidate[1] + 1)
            db.execute(
                "UPDATE job SET status='RUNNING',lease_owner=?,lease_token=?,lease_expires_at=?,heartbeat_at=?,"
                "updated_by=?,updated_at=? WHERE id=?",
                (owner, lease.token, self._time(duration), stamp, owner, stamp, lease.job),
            )
            _event(db, lease.job, "started", stamp)
            return lease

    def _owned(self, db, lease, stamp):
        row = db.execute(
            "SELECT * FROM job WHERE id=? AND lease_owner=? AND lease_token=? AND lease_expires_at>? "
            "AND status IN ('RUNNING','CANCELLING')",
            (lease.job, lease.owner, lease.token, stamp),
        ).fetchone()
        if not row:
            raise RuntimeError("LEASE_LOST")
        return row

    def heartbeat(self, lease, duration=60):
        if not 1 <= duration <= 600:
            raise ValueError("LEASE_DURATION_INVALID")
        with transaction(self.path) as db:
            stamp = self._time()
            state = self._owned(db, lease, stamp)
            db.execute("UPDATE job SET lease_expires_at=?,heartbeat_at=? WHERE id=?",
                       (self._time(duration), stamp, lease.job))
            return state["status"] == "RUNNING"

    def progress(self, lease, stage, code, *, task=None, details=None):
        with transaction(self.path) as db:
            stamp = self._time()
            if self._owned(db, lease, stamp)["status"] != "RUNNING":
                return
            db.execute("UPDATE job SET stage=?,updated_by=?,updated_at=? WHERE id=?",
                       (stage, lease.owner, stamp, lease.job))
            _event(db, lease.job, "progress", stamp, task, code=code, details=details)

    def checkpoint(self, lease, *, key, kind, fingerprint, output_bytes, completed, total):
        checksum = hashlib.sha256(output_bytes).hexdigest()
        with transaction(self.path) as db:
            stamp = self._time()
            state = self._owned(db, lease, stamp)
            if state["status"] != "RUNNING":
                raise RuntimeError("CANCEL_REQUESTED")
            if completed < state["completed_units"] or (total is not None and completed > total):
                raise ValueError("JOB_PROGRESS_INVALID")
            task = db.execute("SELECT * FROM task WHERE job_id=? AND task_key=?", (lease.job, key)).fetchone()
            data = json.dumps({"sha256": checksum})
            if task:
                if task["input_fingerprint"] != fingerprint or task["checkpoint_json"] != data:
                    raise ValueError("CHECKPOINT_MISMATCH")
                return task["id"]
            identifier = str(uuid4())
            db.execute(
                "INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,attempt_count,checkpoint_json,"
                "started_at,finished_at) VALUES (?,?,?,?,'SUCCEEDED',?,1,?,?,?)",
                (identifier, lease.job, key, kind, fingerprint, data, stamp, stamp),
            )
            db.execute(
                "UPDATE job SET stage=?,completed_units=?,total_units=?,updated_by=?,updated_at=? WHERE id=?",
                (kind, completed, total, lease.owner, stamp, lease.job),
            )
            _event(db, lease.job, "progress", stamp, identifier)
            return identifier

    def finish(self, lease, success):
        with transaction(self.path) as db:
            stamp = self._time()
            state = self._owned(db, lease, stamp)
            if state["status"] == "CANCELLING":
                status, event = "CANCELLED", "cancelled"
            elif success:
                status, event = "SUCCEEDED", "completed"
            else:
                status, event = "FAILED", "failed"
            db.execute(
                "UPDATE job SET status=?,lease_owner=NULL,lease_expires_at=NULL,updated_by=?,updated_at=? WHERE id=?",
                (status, lease.owner, stamp, lease.job),
            )
            if status in {"FAILED", "CANCELLED"}:
                db.execute("UPDATE task SET status=?,finished_at=? WHERE job_id=? AND status IN ('RUNNING','PENDING')",
                           (status, stamp, lease.job))
            _event(db, lease.job, event, stamp)

    def _select(self, db, job, project_codes):
        row = db.execute(
            "SELECT j.*,p.code FROM job j JOIN project p ON p.id=j.project_id WHERE j.id=?", (job,)
        ).fetchone()
        if row is None or row["code"] not in project_codes:
            raise PermissionError("JOB_SCOPE_MISMATCH")
        return row

    def transition(self, job, actor, project_codes, command):
        with transaction(self.path) as db:
            selected = self._select(db, job, project_codes)
            state = selected["status"]
            stamp = self._time()
            if command == "resume" and state in {"INTERRUPTED", "FAILED"}:
                daily = db.execute(
                    "SELECT json_extract(checkpoint_json,'$.daily') FROM task WHERE job_id=? AND task_key='acquire'",
                    (job,),
                ).fetchone()
                if daily and daily[0] and db.execute(
                    "SELECT 1 FROM job WHERE id!=? AND project_id=? AND "
                    "(status IN ('QUEUED','RUNNING','CANCELLING') OR status='SUCCEEDED' AND created_at>?)",
                    (job, selected["project_id"], selected["created_at"]),
                ).fetchone():
                    raise ValueError("SCAN_RESUME_CONFLICT")
                status, event, cancel_at = "QUEUED", "queued", None
            elif command == "cancel" and state in {"QUEUED", "RUNNING"}:
                status, event = ("CANCELLED", "cancelled") if state == "QUEUED" else ("CANCELLING", "warning")
                cancel_at = stamp
            else:
                raise ValueError("JOB_TRANSITION_REJECTED")
            db.execute(
                "UPDATE job SET status=?,cancel_requested_at=?,updated_by=?,updated_at=? WHERE id=?",
                (status, cancel_at, actor, stamp, job),
            )
            _event(db, job, event, stamp)
            return status

    def replay(self, job, project_codes, cursor=0):
        if not 0 <= cursor <= (2**63 - 1):
            raise ValueError("EVENT_CURSOR_INVALID")
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            self._select(db, job, project_codes)
            rows = db.execute(
                "SELECT id,job_id,task_id,event_type,message_code,safe_params_json,emitted_at "
                "FROM job_event WHERE job_id=? AND id>? ORDER BY id LIMIT 100", (job, cursor)
            ).fetchall()
            return [
                dict(id=row["id"], job_id=job, task_id=row["task_id"], event_type=row["event_type"],
                     message_code=row["message_code"],
                     message=PROGRESS_MESSAGES.get(row["message_code"], MESSAGES[row["event_type"]]),
                     emitted_at=row["emitted_at"], **json.loads(row["safe_params_json"]))
                for row in rows
            ]


def event_frames(events):
    for event in events:
        body = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        yield f"id: {event['id']}\nevent: {event['event_type']}\ndata: {body}\n\n"
