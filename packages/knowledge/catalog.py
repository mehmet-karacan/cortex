"""Parametreli ve kapsam filtreli katalog sorguları."""
import json
import re
import sqlite3
import time
from contextlib import contextmanager


TERM = re.compile(r"[^\W_]+", re.UNICODE)
ORACLE_KEY = re.compile(r'(?:[A-Za-z][A-Za-z0-9_$#]*|"(?:""|[^"])+")(?:\.(?:[A-Za-z][A-Za-z0-9_$#]*|"(?:""|[^"])+"))*')
ORACLE_PARTS = re.compile(r'"(?:""|[^"])+"|[^."]+')
ACL = "(SELECT value FROM json_each(:scopes))"
CONTEXT_COMPILER_VERSIONS = frozenset({
    "cortex-structural-v11", "cortex-structural-v12", "cortex-structural-v13", "cortex-structural-v14",
    "cortex-structural-v15", "cortex-structural-v16", "cortex-structural-v17", "cortex-structural-v18",
    "cortex-structural-v19", "cortex-structural-v20", "cortex-structural-v21", "cortex-structural-v22",
    "cortex-structural-v23", "cortex-structural-v24",
})


def lexical_query(query):
    if not isinstance(query, str) or not 1 <= len(query) <= 2000:
        raise ValueError("QUERY_INVALID")
    terms = TERM.findall(query)
    if len(terms) > 32:
        raise ValueError("QUERY_TOO_COMPLEX")
    return " AND ".join(f'"{term}"' for term in terms)


def oracle_key(name):
    if not ORACLE_KEY.fullmatch(name):
        return None
    parts = []
    for token in ORACLE_PARTS.findall(name):
        if token.startswith('"'):
            value = token[1:-1]
            if value.isascii() and re.fullmatch(r"[A-Z][A-Z0-9_$#]*", value):
                token = value
        else:
            token = token.upper()
        parts.append(token)
    return ".".join(parts)


class Catalog:
    def __init__(self, manifest, database, scopes):
        self.manifest = manifest
        self.database = database
        self.database.row_factory = sqlite3.Row
        approved = [
            policy["id"] for policy in manifest["security"]["visibility_policies"]
            if set(policy["requires_all"]).issubset(scopes)
        ]
        self.parameters = {"scopes": json.dumps(approved)}

    @contextmanager
    def time_limit(self, seconds=4):
        deadline = time.monotonic() + seconds
        self.database.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        try:
            yield
        finally:
            self.database.set_progress_handler(None, 0)

    def _all(self, sql, **parameters):
        return self.database.execute(sql, self.parameters | parameters).fetchall()

    def search(self, query, kinds=None, components=None, limit=10, offset=0):
        if not 1 <= limit <= 30 or not 0 <= offset <= 300:
            raise ValueError("SEARCH_LIMIT_INVALID")
        results = self.search_candidates(query, kinds, components, offset+limit+1)
        return results[offset:offset+limit], len(results) > offset+limit

    def contextual_search(self, query, kinds=None, components=None, limit=10, offset=0):
        direct, more = self.search(query, kinds, components, limit, offset)
        if direct or more or self.manifest["provenance"]["compiler_version"] not in CONTEXT_COMPILER_VERSIONS:
            return direct, more
        cap = offset + limit + 1
        if " " not in query.strip() or not self.database.execute("SELECT 1 FROM chunk_context LIMIT 1").fetchone():
            return direct, more
        related = [self.entity(item["id"]) for item in self.related_candidates(query, kinds, components)]
        options = {row["id"]: row for row in related}
        for row in self.search_candidates(query, kinds, components, cap, relaxed=True):
            options.setdefault(row["id"], row)
        rows = list(options.values())
        return rows[offset:offset+limit], len(rows) > offset+limit

    def search_candidates(self, query, kinds, components, cap, *, relaxed=False):
        terms = lexical_query(query)
        if relaxed:
            terms = terms.replace('" AND "', '" OR "')
        common = f"""
            FROM entity e
            JOIN source_file f ON f.id=e.source_file_id
            JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id
        """
        scope = f"""
            e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
            AND (:kinds IS NULL OR e.kind IN (SELECT value FROM json_each(:kinds)))
            AND (:components IS NULL OR s.component_id IN (SELECT value FROM json_each(:components)))
        """
        name_match = """(e.id=:query OR e.lookup_key=:query OR e.display_name=:query OR
            (e.kind IN ('table','column','view','routine') AND e.lookup_key=:oracle))"""
        exact = f"SELECT e.*,s.component_id {common} WHERE {scope} AND {name_match} ORDER BY e.id LIMIT :cap"
        match = f"""WITH hits AS MATERIALIZED (
            SELECT e.id,bm25(chunk_fts) AS rank {common}
                JOIN chunk c ON c.entity_id=e.id JOIN chunk_fts ON c.id=chunk_fts.rowid
                WHERE chunk_fts MATCH :terms AND c.visibility_scope IN {ACL}
                AND {scope} AND NOT COALESCE({name_match},0)
            ), ranked AS (
                SELECT id,min(rank) AS rank FROM hits GROUP BY id ORDER BY rank,id LIMIT :cap
            )
            SELECT e.*,s.component_id,ranked.rank {common} JOIN ranked ON ranked.id=e.id
            ORDER BY ranked.rank,e.id
        """
        options = dict(query=query, oracle=oracle_key(query), kinds=json.dumps(kinds) if kinds else None,
                       components=json.dumps(components) if components else None, terms=terms,
                       cap=cap)
        primary = self._all(exact, **options)
        extra = self._all(match, **options) if terms and len(primary) < options["cap"] else []
        return [*primary, *extra][:cap]

    def related_candidates(self, query, kinds, components, limit=30):
        words = " " + " ".join(TERM.findall(query.casefold())) + " "
        candidates = {}
        for row in self.search_candidates(query, None, None, 48, relaxed=True):
            title = " ".join(TERM.findall(row["display_name"].casefold()))
            if len(title) >= 4 and f" {title} " in words:
                candidates.setdefault(title, []).append(row["id"])
        seeds = [keys[0] for title, keys in sorted(candidates.items(), key=lambda entry: (-len(entry[0]), entry[0]))
                 if len(keys) == 1][:4]
        if not seeds:
            return []
        return self._all(f"""
            SELECT neighbor.id,min(r.kind) AS relation_kind
            FROM relation r JOIN entity neighbor ON neighbor.id=r.to_entity_id
            JOIN entity seed ON seed.id=r.from_entity_id
            JOIN source_file f ON f.id=neighbor.source_file_id
            JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id
            WHERE seed.id IN (SELECT value FROM json_each(:seeds))
            AND r.verification_status='VERIFIED' AND neighbor.verification_status='VERIFIED'
            AND r.visibility_scope IN {ACL} AND neighbor.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
            AND (:kinds IS NULL OR neighbor.kind IN (SELECT value FROM json_each(:kinds)))
            AND (:components IS NULL OR s.component_id IN (SELECT value FROM json_each(:components)))
            AND EXISTS (SELECT 1 FROM relation_evidence re JOIN evidence ev ON ev.id=re.evidence_id
                JOIN source_file ef ON ef.id=ev.source_file_id WHERE re.relation_id=r.id
                AND ev.visibility_scope IN {ACL} AND ef.visibility_scope IN {ACL})
            GROUP BY neighbor.id ORDER BY count(DISTINCT seed.id) DESC,relation_kind,neighbor.id LIMIT :limit""",
            seeds=json.dumps(seeds), kinds=json.dumps(kinds) if kinds else None,
            components=json.dumps(components) if components else None, limit=limit)

    def entity(self, entity_id):
        rows = self._all(f"""SELECT e.*,s.component_id,f.language FROM entity e JOIN source_file f
                         ON e.source_file_id=f.id JOIN source_snapshot_item s ON f.source_snapshot_item_id=s.id
                         WHERE e.id=:identifier AND e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}""",
                         identifier=entity_id)
        return rows[0] if rows else None

    def entity_evidence(self, entity, limit):
        return self._all(f"""SELECT l.evidence_id FROM entity_evidence l JOIN evidence e ON e.id=l.evidence_id
                             WHERE l.entity_id=:identifier AND e.visibility_scope IN {ACL}
                             ORDER BY l.evidence_id LIMIT :limit""", identifier=entity, limit=limit)

    def candidate_summary(self, entity):
        rows = self._all(f"""SELECT c.id,c.body FROM chunk c
                             WHERE c.entity_id=:entity AND c.visibility_scope IN {ACL}
                             AND c.verification_status='CANDIDATE' AND c.title='Aday açıklama'
                             ORDER BY c.id LIMIT 1""", entity=entity)
        if not rows:
            return None, []
        proofs = self._all(f"""SELECT e.id FROM chunk_evidence l JOIN evidence e ON e.id=l.evidence_id
                               JOIN source_file f ON f.id=e.source_file_id WHERE l.chunk_id=:chunk
                               AND e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
                               ORDER BY e.id LIMIT 8""", chunk=rows[0]["id"])
        return (rows[0]["body"], [row[0] for row in proofs]) if proofs else (None, [])

    def entity_versions(self):
        return self.database.execute(f"""
            SELECT e.id,e.display_name,e.properties_json,e.verification_status,
                   (SELECT group_concat(content_hash,';') FROM (
                        SELECT c.content_hash FROM chunk c WHERE c.entity_id=e.id AND c.visibility_scope IN {ACL}
                        ORDER BY c.chunk_key
                   )) AS evidence_content
            FROM entity e JOIN source_file f ON f.id=e.source_file_id
            WHERE e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
            ORDER BY e.id
        """, self.parameters)

    def relation_evidence(self, relation, limit=30):
        return self._all(f"""SELECT l.evidence_id FROM relation_evidence l JOIN evidence e ON e.id=l.evidence_id
                             JOIN source_file f ON f.id=e.source_file_id
                             WHERE l.relation_id=:identifier AND e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
                             ORDER BY l.evidence_id LIMIT :limit""", identifier=relation, limit=limit)

    def evidence(self, identifiers):
        return self._all(f"""
            SELECT e.*,f.relative_path,f.parser_id,f.parser_version,s.id AS source_snapshot_item_id,
                   s.source_key,s.component_id,s.revision,s.kind
            FROM evidence e JOIN source_file f ON e.source_file_id=f.id
            JOIN source_snapshot_item s ON f.source_snapshot_item_id=s.id
            WHERE e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
            AND e.id IN (SELECT value FROM json_each(:identifiers)) ORDER BY e.id
        """, identifiers=json.dumps(identifiers))

    def relations(self, identifier, direction, depth, statuses, kinds, limit, offset=0, *, preferred=None):
        if direction not in {"outgoing", "incoming", "both"} or not 1 <= depth <= 3 or not 1 <= limit <= 100:
            raise ValueError("GRAPH_LIMIT_INVALID")
        if not 0 <= offset <= 300:
            raise ValueError("GRAPH_LIMIT_INVALID")
        if self.entity(identifier) is None:
            return None
        found, visited, frontier = {}, {identifier}, {identifier}
        reached, cutoff = 0, False
        order = "r.id=:preferred DESC, r.id" if preferred is not None else "r.id"
        sql = f"""
            SELECT r.* FROM relation r JOIN entity a ON r.from_entity_id=a.id JOIN entity b ON r.to_entity_id=b.id
            JOIN source_file fa ON fa.id=a.source_file_id JOIN source_file fb ON fb.id=b.source_file_id
            WHERE r.visibility_scope IN {ACL} AND a.visibility_scope IN {ACL} AND b.visibility_scope IN {ACL}
            AND fa.visibility_scope IN {ACL} AND fb.visibility_scope IN {ACL}
            AND r.verification_status IN (SELECT value FROM json_each(:statuses))
            AND (:kinds IS NULL OR r.kind IN (SELECT value FROM json_each(:kinds))) AND
            ((:direction!='incoming' AND r.from_entity_id IN (SELECT value FROM json_each(:frontier))) OR
             (:direction!='outgoing' AND r.to_entity_id IN (SELECT value FROM json_each(:frontier))))
            ORDER BY {order} LIMIT 402
        """
        for hop in range(1, depth+1):
            rows = self._all(sql, direction=direction, statuses=json.dumps(statuses),
                             kinds=json.dumps(kinds) if kinds else None, frontier=json.dumps(sorted(frontier)),
                             preferred=preferred)
            if not rows:
                break
            reached = hop
            upcoming = set()
            for row in rows:
                found.setdefault(row["id"], row)
                upcoming.update((row["from_entity_id"], row["to_entity_id"]))
            cutoff = len(found) > offset + limit
            frontier = upcoming - visited
            if cutoff or not frontier:
                break
            visited.update(frontier)
        page = []
        node_ids = {identifier}
        for row in list(found.values())[offset:offset+limit]:
            candidate = node_ids | {row["from_entity_id"], row["to_entity_id"]}
            if len(candidate) > 100:
                cutoff = True
                break
            node_ids = candidate
            page.append(row)
        return [self.entity(key) for key in sorted(node_ids)], page, reached, cutoff

    def visible_counts(self):
        queries = {
            "entity": f"SELECT count(*) FROM entity WHERE visibility_scope IN {ACL}",
            "relation": f"SELECT count(*) FROM relation WHERE visibility_scope IN {ACL}",
            "evidence": f"SELECT count(*) FROM evidence WHERE visibility_scope IN {ACL}",
            "source_file": f"SELECT count(*) FROM source_file WHERE visibility_scope IN {ACL}",
        }
        return {name: self._all(sql)[0][0] for name, sql in queries.items()}

    def inventory(self):
        sources = self._all(f"""
            SELECT s.source_key,s.kind,s.component_id,v.status,
                   CASE WHEN v.inspected_count=count(f.id) THEN v.inspected_count END AS inspected_count,
                   CASE WHEN v.inspected_count=count(f.id) THEN v.unresolved_count END AS unresolved_count,
                   sum(CASE WHEN f.parse_status IN ('PARSED','PARTIAL') THEN 1 ELSE 0 END) AS parsed_files,
                   sum(CASE WHEN f.parse_status='PARSED' THEN 1 ELSE 0 END) AS fully_parsed_files,
                   sum(CASE WHEN f.parse_status='PARTIAL' THEN 1 ELSE 0 END) AS partially_parsed_files
            FROM coverage v JOIN source_snapshot_item s ON v.source_snapshot_item_id=s.id
            LEFT JOIN source_file f ON f.source_snapshot_item_id=s.id AND f.visibility_scope IN {ACL}
            WHERE v.visibility_scope IN {ACL} AND v.capability='structural'
            GROUP BY v.id ORDER BY s.component_id,s.source_key
        """)
        kinds = self._all(f"""
            SELECT s.component_id,e.kind,count(*) AS count
            FROM entity e JOIN source_file f ON f.id=e.source_file_id
            JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id
            WHERE e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
            GROUP BY s.component_id,e.kind ORDER BY s.component_id,e.kind
        """)
        technologies = self._all(f"""
            SELECT s.component_id,f.language AS language,f.parser_id AS parser,count(*) AS count
            FROM source_file f JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id
            WHERE f.visibility_scope IN {ACL}
            GROUP BY s.component_id,f.language,f.parser_id ORDER BY s.component_id,f.language,f.parser_id
        """)
        declarations = self._all(f"""
            SELECT s.component_id,json_extract(e.properties_json,'$.technology') AS technology,count(*) AS count
            FROM entity e JOIN source_file f ON f.id=e.source_file_id
            JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id
            WHERE e.kind='technology_manifest' AND e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
            GROUP BY s.component_id,technology ORDER BY s.component_id,technology
        """)
        links = self._all(f"""
            WITH grouped AS (
            SELECT sf.component_id AS origin,st.component_id AS target,r.kind,r.verification_status,
                   count(*) AS count,min(r.id) AS sample_relation
            FROM relation r JOIN entity a ON r.from_entity_id=a.id JOIN entity b ON r.to_entity_id=b.id
            JOIN source_file fa ON a.source_file_id=fa.id JOIN source_file fb ON b.source_file_id=fb.id
            JOIN source_snapshot_item sf ON fa.source_snapshot_item_id=sf.id
            JOIN source_snapshot_item st ON fb.source_snapshot_item_id=st.id
            WHERE r.visibility_scope IN {ACL} AND a.visibility_scope IN {ACL} AND b.visibility_scope IN {ACL}
            AND fa.visibility_scope IN {ACL} AND fb.visibility_scope IN {ACL}
            GROUP BY sf.component_id,st.component_id,r.kind,r.verification_status
            )
            SELECT grouped.*,r.from_entity_id AS sample_entity FROM grouped JOIN relation r ON r.id=grouped.sample_relation
            ORDER BY grouped.origin,grouped.target,grouped.kind,grouped.verification_status
        """)
        return dict(sources=list(map(dict, sources)), kinds=list(map(dict, kinds)),
                    technologies=list(map(dict, technologies)), declared_technologies=list(map(dict, declarations)),
                    links=list(map(dict, links)))

    def inventory_readiness(self):
        row = self._all(f"""
            SELECT count(*) AS visible_chunks,
                   sum(CASE WHEN c.verification_status='CANDIDATE' AND c.title='Aday açıklama' THEN 1 ELSE 0 END) AS candidate_summaries,
                   count(DISTINCT CASE WHEN json_extract(e.properties_json,'$.analysis.review_decision')='SUPPORTED'
                                       THEN e.id END) AS reviewed_claims,
                   sum(CASE WHEN EXISTS(SELECT 1 FROM chunk_vector v WHERE v.chunk_id=c.id) THEN 1 ELSE 0 END) AS vector_chunks
            FROM chunk c LEFT JOIN entity e ON c.entity_id=e.id LEFT JOIN source_file f ON e.source_file_id=f.id
            WHERE c.visibility_scope IN {ACL} AND
                  (c.entity_id IS NULL OR (e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}))
        """)[0]
        embedding = self.manifest["provenance"]["model_profile"]["embedding"]["enabled"]
        return dict(candidate_summaries=row["candidate_summaries"] or None,
                    reviewed_claims=row["reviewed_claims"] or None,
                    vector_chunks=(row["vector_chunks"] or 0) if embedding and row["visible_chunks"] else None,
                    visible_chunks=row["visible_chunks"],
                    embedding_applied=embedding if row["visible_chunks"] else None)

    def browse(self, components=None, kinds=None, limit=30):
        return self._all(f"""
            SELECT e.*,s.component_id FROM entity e JOIN source_file f ON f.id=e.source_file_id
            JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id
            WHERE e.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
            AND (:components IS NULL OR s.component_id IN (SELECT value FROM json_each(:components)))
            AND (:kinds IS NULL OR e.kind IN (SELECT value FROM json_each(:kinds)))
            ORDER BY e.display_name,e.id LIMIT :limit
        """, components=json.dumps(components) if components else None,
            kinds=json.dumps(kinds) if kinds else None, limit=limit)

    def components(self):
        return [row[0] for row in self._all(f"""
            SELECT DISTINCT s.component_id FROM source_snapshot_item s JOIN source_file f ON f.source_snapshot_item_id=s.id
            WHERE f.visibility_scope IN {ACL} ORDER BY s.component_id LIMIT 100
        """)]

    def visible_coverage(self):
        rows = self._all(f"SELECT * FROM coverage WHERE visibility_scope IN {ACL}")
        return dict(
            status="partial" if not rows or any(row["status"] != "SUPPORTED" for row in rows) else "supported",
            included_source_count=len({row["source_snapshot_item_id"] for row in rows}),
            unresolved_count=sum(row["unresolved_count"] for row in rows) if rows else None,
            limitations=sorted({row["reason_code"] for row in rows if row["reason_code"]})[:25],
        )
