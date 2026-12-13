"""Derleme aşamaları, kalıcı geçişler ve kullanıcıya açık durum."""

import json

from apps.management.queue import _event
from apps.management.registry import transaction


PHASES = ("snapshot", "parse", "discovery", "analysis", "synthesis", "verification", "vectorize", "package")
STATES = {"RUNNING", "SUCCEEDED", "PARTIAL", "SKIPPED"}


def record(db, job, stamp, phase, state):
    if phase not in PHASES or state not in STATES:
        raise ValueError("BUILD_PHASE_INVALID")
    _event(db, job, "progress", stamp, code="BUILD_PHASE",
           details={"phase": phase, "phase_status": state})


def transition(queue, lease, phase, state):
    with transaction(queue.path) as db:
        stamp = queue._time()
        if queue._owned(db, lease, stamp)["status"] == "RUNNING":
            record(db, lease.job, stamp, phase, state)


def snapshot(db, job):
    rows = db.execute("""
        SELECT id, json_extract(safe_params_json,'$.phase') AS phase,
                   json_extract(safe_params_json,'$.phase_status') AS state
        FROM job_event WHERE job_id=? AND message_code='BUILD_PHASE' ORDER BY id
    """, (job["id"],)).fetchall()
    last_start = db.execute("SELECT max(id) FROM job_event WHERE job_id=? AND event_type='started'",
                            (job["id"],)).fetchone()[0] or 0
    states = {}
    for event_id, phase, state in rows:
        states[phase] = (state, event_id)
    terminal = {"FAILED", "CANCELLED", "INTERRUPTED"}
    initial = "PENDING" if rows or job["status"] == "QUEUED" else "UNKNOWN"
    result = []
    for phase in PHASES:
        state, event_id = states.get(phase, (initial, 0))
        if state == "RUNNING":
            if job["status"] in terminal:
                state = job["status"]
            elif job["status"] == "QUEUED" or event_id < last_start:
                state = "PENDING"
        result.append({"phase": phase, "status": state, "event_id": event_id})
    return result
