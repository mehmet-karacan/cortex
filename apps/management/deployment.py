from contextlib import closing
from uuid import uuid4

from apps.management.publication import activate
from apps.management.registry import now, require_complete_sources, transaction, verify_project
from packages.compiler.model import identity
from packages.knowledge.current import CurrentPackage, IDENTIFIER, read_bounded, read_pointer


class Deployment:
    def __init__(self, path, workspace, *, environment, receipt_key, targets):
        self.path, self.workspace = path, workspace
        self.environment, self.receipt_key = environment, receipt_key
        self.targets = targets

    def publish(self, principal, body):
        if "package:publish" not in principal.scopes or body["environment_key"] != self.environment:
            raise PermissionError("PUBLICATION_SCOPE_REQUIRED")
        package, release, handle = (body[key] for key in ("package_id", "application_release_id",
                                                           "deployment_manifest_handle"))
        if not all(IDENTIFIER.fullmatch(value) for value in (package, release, handle)):
            raise ValueError("RELEASE_ID_INVALID")
        with transaction(self.path) as database:
            artifact = database.execute("SELECT * FROM build_artifact WHERE package_id=?", (package,)).fetchone()
            if artifact is None:
                raise PermissionError("PACKAGE_SCOPE_MISMATCH")
            project = verify_project(database, artifact["project_id"], principal.projects)["code"]
            target = self.targets.get(project)
            if target is None or target[1] != release or artifact["status"] != "APPROVED":
                raise ValueError("APPROVAL_OR_RELEASE_MISSING")
            require_complete_sources(database, artifact)
            root = target[0]
            deployment = str(uuid4())
            stamp = now()
            database.execute(
                "INSERT INTO deployment_record VALUES (?,?,?,?,?,NULL,'REQUESTED',?,?,?,?)",
                (deployment, artifact["id"], artifact["project_id"], self.environment, release,
                 principal.subject, stamp, principal.subject, stamp),
            )
        try:
            receipt = read_bounded(self.workspace / "deployment-receipts" / f"{handle}.json", 1024 * 1024)
            current = CurrentPackage(root, project, release, self.environment, self.receipt_key)
            # A retried operation may have committed the pointer before the database acknowledgement.
            existing = read_pointer(root) if (root / "current.json").is_file() else None
            if existing and existing["package_id"] == package:
                active, conn = current()
                with closing(conn):
                    if read_bounded(root / "receipts" / f"{package}.json", 1024*1024) != receipt:
                        raise ValueError("RECEIPT_MISMATCH")
                pointer = existing
            else:
                with transaction(self.path) as database:
                    require_complete_sources(database, artifact)
                    pointer = activate(
                        root, self.workspace / "packages" / package, project=project, environment=self.environment,
                        release_id=release, expected_previous=body["expected_active_package_id"], receipt_bytes=receipt,
                        key=self.receipt_key, expected_hash=artifact["manifest_sha256"],
                    )
            observed, connection = current()
            connection.close()
            if observed["package_id"] != package:
                raise ValueError("RUNTIME_RECEIPT_MISMATCH")
        except (ValueError, OSError):
            with transaction(self.path) as database:
                database.execute("UPDATE deployment_record SET status='FAILED',updated_at=? WHERE id=?", (now(), deployment))
            raise ValueError("DEPLOYMENT_FAILED") from None
        receipt_hash = identity(pointer, "runtime-open-verified")
        with transaction(self.path) as database:
            if read_pointer(root) != pointer:
                raise ValueError("PUBLICATION_CONFLICT")
            database.execute("UPDATE deployment_record SET status='RETIRED',updated_at=?,updated_by=? "
                             "WHERE project_id=? AND environment_key=? AND status='ACTIVATED'",
                             (now(), principal.subject, artifact["project_id"], self.environment))
            database.execute(
                "UPDATE deployment_record SET status='ACTIVATED',runtime_receipt_sha256=?,updated_at=? WHERE id=?",
                (receipt_hash, now(), deployment),
            )
            database.execute("INSERT INTO audit_event VALUES (?,?,'activate','deployment_record',?,'ACTIVATED','{}',?)",
                             (str(uuid4()), principal.subject, deployment, now()))
            result = dict(database.execute("SELECT * FROM deployment_record WHERE id=?", (deployment,)).fetchone())
            result.pop("project_id")
            result.pop("build_artifact_id")
            return result | {"package_id": package}
