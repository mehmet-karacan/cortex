"""Kurum erişimi için yalnız sabit ve küçük sentetik denemeler."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from apps.management.models import (
    CODE, DEEPSEEK, EMBEDDING, QWEN, Budget, ModelFault, completion_content, embedding_dimensions,
    from_environment, measured_call,
)
from apps.management.queue import Queue
from apps.management.registry import new_project, now, transaction
from packages.contracts import parse_json
from packages.contracts.sqlite_schema import create_database


def smoke(profile):
    try:
        connection = from_environment(profile)
    except (OSError, ValueError) as error:
        codes = {"APPROVED_ORIGIN_MISSING", "ORIGIN_REJECTED", "SECRET_UNAVAILABLE", "SECRET_PATH_REJECTED"}
        code = str(error)
        return [{"profile": profile, "status": "NOT_RUN",
                 "code": code if code in codes else "APPROVED_CONNECTION_UNAVAILABLE"}]

    def json_smoke(body):
        try:
            data = parse_json(completion_content(body))
            if data != {"status": "ok"}:
                raise ValueError
            return True
        except (ValueError, TypeError):
            raise ModelFault("JSON_SMOKE_REJECTED") from None

    with connection, TemporaryDirectory() as directory:
        path = Path(directory) / "smoke.sqlite"
        create_database(path, "management")
        queue = Queue(path)
        with transaction(path) as db:
            project = new_project(db, "gpu", "GPU", "local-smoke", {"gpu"})
            db.execute("INSERT INTO source_snapshot VALUES (?,?,?,?,'unverified',NULL,?,?)",
                       ("synthetic", project, "0"*64, "1"*64, "local-smoke", now()))
        job = queue.enqueue(project, "synthetic", "local-smoke", {"gpu"})
        lease = queue.claim("local-smoke", duration=120)
        results = []
        for model in (DEEPSEEK, QWEN, EMBEDDING):
            task = str(uuid4())
            with transaction(path) as db:
                db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint) "
                           "VALUES (?,?,?,?,'RUNNING','local-smoke-v1')", (task, job, model, profile))
            embedding = model == EMBEDDING
            data = {"input": ["Cortex sentetik bağlantı denemesi."]} if embedding else {
                "messages": [{"role": "user", "content": 'Return only this JSON object: {"status":"ok"}'}],
                "max_tokens": 64, "stream": False,
            }
            record = {"profile": profile, "model": model}
            try:
                checked = measured_call(
                    queue, lease, task, connection, model, "embedding" if embedding else "completion",
                    data, "SMOKE_IDENTITY_UNVERIFIED", Budget(1024, 64, 2_000_000, 3),
                    embedding_dimensions if embedding else json_smoke,
                )
                record["status"] = "PASS"
                if embedding:
                    record["dimensions"] = checked
            except ModelFault as exc:
                record.update(status="FAIL", code=str(exc))
            with transaction(path) as db:
                row = db.execute("SELECT status,usage_status,input_tokens,output_tokens,cost_status,duration_ms "
                                 "FROM model_call WHERE task_id=?", (task,)).fetchone()
                if row:
                    record["usage"] = dict(row)
            results.append(record)
        queue.finish(lease, all(result["status"] == "PASS" for result in results))
        return results


def main():
    parser = argparse.ArgumentParser(description="Sentetik LiteLLM bağlantı denemesi")
    parser.add_argument("profile", choices=[*CODE, "both"])
    arguments = parser.parse_args()
    profiles = CODE if arguments.profile == "both" else (arguments.profile,)
    for profile in profiles:
        for result in smoke(profile):
            print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
