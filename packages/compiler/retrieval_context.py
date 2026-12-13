"""Doğrulanmış kaynak ve ilişki kanıtından arama parçaları üretir."""
from contextlib import closing

from packages.compiler.ingest import SIGNATURE, digest
from packages.compiler.model import identity


CONTEXT_VERSION = "evidence-context-v1"
TEXT_BYTES = 640
TITLE_BYTES = 112
CONTEXT_BYTES = 224

RELATIONS = ("contains", "declares", "depends_on", "implements", "routes_to", "reads_physical",
             "writes_physical", "transforms_to", "stages_in", "used_in_condition")


def bounded(text, limit):
    return text.encode("utf-8")[:limit].decode("utf-8", errors="ignore")


def text_parts(body):
    start = 0
    while body:
        part = bounded(body, TEXT_BYTES)
        if len(part) < len(body):
            boundary = max(part.rfind("\n"), part.rfind(" "))
            if boundary >= len(part) // 2:
                part = part[:boundary + 1]
        end = start + len(part.encode("utf-8"))
        yield start, end, part
        body, start = body[len(part):], end


def _context(database, entity, scope, component, kind, qualified_name):
    marker = ",".join("?" for _ in RELATIONS)
    parameters = (entity, scope, *RELATIONS, scope, scope, scope)
    lines = [f"{kind} {component} {qualified_name}"]
    proof_ids = []
    for local, remote, word in (("to", "from", "gelen"), ("from", "to", "giden")):
        rows = database.execute(
            f"""SELECT r.kind,p.qualified_name,min(v.id)
                FROM relation r JOIN entity p ON p.id=r.{remote}_entity_id
                JOIN relation_evidence re ON re.relation_id=r.id JOIN evidence v ON v.id=re.evidence_id
                WHERE r.{local}_entity_id=? AND r.visibility_scope=? AND r.verification_status='VERIFIED'
                AND r.kind IN ({marker}) AND p.visibility_scope=? AND v.visibility_scope=?
                AND p.verification_status='VERIFIED'
                AND EXISTS (SELECT 1 FROM source_file f WHERE f.id=v.source_file_id AND f.visibility_scope=?)
                GROUP BY r.kind,p.qualified_name
                ORDER BY r.kind,p.qualified_name LIMIT 3""", parameters,
        )
        for relation, name, proof in rows:
            line = f"{word} {relation} {name}"
            if not SIGNATURE.search(line) and len("\n".join([*lines, line]).encode()) <= CONTEXT_BYTES:
                lines.append(line)
                proof_ids.append(proof)
    prefix = "\n".join(lines)
    return bounded(prefix, CONTEXT_BYTES) if not SIGNATURE.search(prefix) else "", proof_ids


def contextualize(database):
    query = """SELECT c.id,e.id,c.visibility_scope,c.title,c.body,s.component_id,e.kind,e.qualified_name,
                      ee.evidence_id,c.verification_status
               FROM chunk c JOIN entity e ON e.id=c.entity_id AND e.visibility_scope=c.visibility_scope
               JOIN entity_evidence ee ON ee.entity_id=e.id AND ee.claim_kind='definition'
               JOIN source_file f ON e.source_file_id=f.id
               JOIN source_snapshot_item s ON f.source_snapshot_item_id=s.id
               WHERE c.verification_status='VERIFIED' AND c.context_prefix=''
               AND c.id>? ORDER BY c.id LIMIT 500"""
    maximum = database.execute("SELECT coalesce(max(id),0) FROM chunk").fetchone()[0]
    cursor = 0
    while cursor < maximum:
        with closing(database.execute(query, (cursor,))) as rows:
            values = rows.fetchall()
        if not values:
            break
        for chunk, entity, scope, title, body, component, kind, name, proof, status in values:
            if chunk > maximum:
                return
            prefix, related = _context(database, entity, scope, component, kind, name)
            label = bounded(title, TITLE_BYTES)
            for position, (start, end, part) in enumerate(text_parts(body)):
                key = identity(entity, CONTEXT_VERSION, position)
                checksum = digest(f"{CONTEXT_VERSION}\n{prefix}\n{label}\n{part}".encode())
                if position == 0:
                    database.execute(
                        "UPDATE chunk SET chunk_key=?,title=?,body=?,context_prefix=?,content_hash=? WHERE id=?",
                        (key, label, part, prefix, checksum, chunk),
                    )
                    identifier = chunk
                else:
                    identifier = database.execute(
                        "INSERT INTO chunk(entity_id,visibility_scope,chunk_key,title,body,context_prefix,content_hash,"
                        "verification_status) VALUES (?,?,?,?,?,?,?,?)",
                        (entity, scope, key, label, part, prefix, checksum, status),
                    ).lastrowid
                database.execute("INSERT INTO chunk_context VALUES (?,?,?,?,?)",
                                 (identifier, CONTEXT_VERSION, position, start, end))
                database.executemany("INSERT OR IGNORE INTO chunk_evidence VALUES (?,?)",
                                     ((identifier, item) for item in (proof, *related)))
        cursor = values[-1][0]


def validate_context(database):
    parts = database.execute(
        """SELECT c.entity_id,c.title,c.body,c.context_prefix,c.content_hash,x.context_version,
                  x.position,x.source_start_utf8,x.source_end_utf8,v.excerpt
           FROM chunk_context x JOIN chunk c ON c.id=x.chunk_id
           JOIN entity_evidence e ON e.entity_id=c.entity_id AND e.claim_kind='definition'
           JOIN chunk_evidence ce ON ce.chunk_id=c.id AND ce.evidence_id=e.evidence_id
           JOIN evidence v ON v.id=e.evidence_id ORDER BY c.entity_id,x.position"""
    )
    prior, count, position, end, source = None, 0, -1, 0, b""
    for entity, title, body, prefix, checksum, version, index, start, stop, excerpt in parts:
        if entity != prior:
            if end != len(source):
                raise ValueError("CHUNK_SOURCE_INCOMPLETE")
            prior, position, end, source = entity, -1, 0, excerpt.encode()
        if (version != CONTEXT_VERSION or index != position + 1 or start != end
            or body.encode() != source[start:stop] or len(body.encode()) > TEXT_BYTES
            or SIGNATURE.search(prefix) or len(prefix.encode()) > CONTEXT_BYTES
            or digest(f"{version}\n{prefix}\n{title}\n{body}".encode()) != checksum):
            raise ValueError("CHUNK_CONTEXT_INVALID")
        position, end, count = index, stop, count + 1
    if end != len(source) or count != database.execute("SELECT count(*) FROM chunk_context").fetchone()[0]:
        raise ValueError("CHUNK_SOURCE_INCOMPLETE")
