"""Discover a small set of editable dossier rules from assigned document metadata."""

from sqlalchemy import func, literal, select, text, union_all

from app.services.case_file_rules import membership, normalize_rules, preview, rule_matches

SUGGESTION_LIMIT = 4
EXAMPLE_LIMIT = 3

# Rank a bounded pool for each kind so a busy correspondent cannot crowd out all
# document-type suggestions. The keys follow the case-insensitive rule compiler.
CANDIDATES = """
    WITH metadata AS (
        SELECT nullif(d.document_type, '') AS type_name,
               c.name AS correspondent_name, nullif(c.short_name, '') AS short_name
        FROM documents d
        LEFT JOIN correspondents c ON c.id=d.correspondent_id AND c.owner_id=:owner
        WHERE d.owner_id=:owner AND NOT d.is_deleted
    ), groups AS (
        SELECT lower(type_name) AS type_key, lower(correspondent_name) AS correspondent_key,
               min(type_name) AS type_name, min(correspondent_name) AS correspondent_name,
               min(short_name) AS short_name, count(*) AS total,
               count(DISTINCT lower(type_name)) AS type_count,
               count(DISTINCT lower(correspondent_name)) AS correspondent_count,
               grouping(lower(type_name), lower(correspondent_name)) AS kind
        FROM metadata
        GROUP BY GROUPING SETS ((lower(type_name), lower(correspondent_name)),
                               (lower(type_name)), (lower(correspondent_name)))
    ), ranked AS (
        SELECT *, row_number() OVER (PARTITION BY kind ORDER BY
            (kind=2 AND type_count>1) DESC, total DESC, type_key, correspondent_key) AS position
        FROM groups
        WHERE (kind=0 AND type_key IS NOT NULL AND correspondent_key IS NOT NULL AND total>=3)
           OR (kind=1 AND type_key IS NOT NULL AND total>=5)
           OR (kind=2 AND correspondent_key IS NOT NULL AND total>=4)
    )
    SELECT kind, type_key, correspondent_key, type_name, correspondent_name, short_name,
           total, type_count, correspondent_count
    FROM ranked WHERE position<=10
    ORDER BY kind, position
"""


def _candidate(group):
    # GROUPING SETS supplies aggregate labels even for omitted keys.
    document_type = group["type_name"] if group["type_key"] is not None else None
    correspondent = group["correspondent_name"] if group["correspondent_key"] is not None else None
    values = (("document_type", document_type), ("correspondent", correspondent))
    rules = []
    for field, value in values:
        if value is not None:
            # Legacy labels with irregular whitespace cannot be represented by
            # the editor's exact-match rules, which normalize whitespace.
            if not value or value != " ".join(value.split()):
                return None
            rules.append(dict(field=field, op="equals", value=value))

    name = group["short_name"] or correspondent
    if document_type and correspondent:
        title = f"{document_type} – {name}"
        reason = f"Dokumenttyp „{document_type}“ bei {name}"
    elif document_type:
        title = document_type
        reason = f"Wiederkehrender Dokumenttyp „{document_type}“"
        if group["correspondent_count"] > 1:
            reason += " bei mehreren Korrespondenten"
    else:
        title = f"Unterlagen zu {name}"
        reason = f"Wiederkehrende Dokumente zu {name}"
        if group["type_count"] > 1:
            reason = f"{group['type_count']} verschiedene Dokumenttypen bei {name}"

    return dict(title=title[:160].rstrip(), reason=reason,
                rules_json=normalize_rules(dict(version=1, group=dict(op="AND", rules=rules))))


def _covered_candidates(db, owner_id, files, candidates):
    """Find candidates with at least 80% overlap in both directions with one dossier."""
    if not files or not candidates:
        return set()
    existing = select(membership(owner_id, files)).cte("existing_membership")
    file_sizes = select(existing.c.file_id, func.count().label("size")).group_by(existing.c.file_id).subquery()
    matches = []
    for index, (_, candidate) in enumerate(candidates):
        member = rule_matches(owner_id, None, candidate["rules_json"]).subquery()
        matches.append(select(literal(index).label("candidate"), member.c.document_id))
    draft = union_all(*matches).cte("candidate_membership")
    draft_sizes = select(draft.c.candidate, func.count().label("size")).group_by(draft.c.candidate).subquery()
    overlap = func.count()
    query = (
        select(draft.c.candidate)
        .select_from(draft)
        .join(existing, existing.c.document_id == draft.c.document_id)
        .join(file_sizes, file_sizes.c.file_id == existing.c.file_id)
        .join(draft_sizes, draft_sizes.c.candidate == draft.c.candidate)
        .group_by(draft.c.candidate, existing.c.file_id, draft_sizes.c.size, file_sizes.c.size)
        .having(overlap * 5 >= draft_sizes.c.size * 4, overlap * 5 >= file_sizes.c.size * 4)
    )
    return set(db.scalars(query))


def discover(db, owner_id):
    groups = db.execute(text(CANDIDATES), {"owner": owner_id}).mappings().all()
    if not groups:
        return []
    files = db.execute(text("""
        SELECT id, title, rules_enabled, rules_json FROM case_files WHERE owner_id=:owner
    """), {"owner": owner_id}).mappings().all()
    titles = {row["title"].casefold() for row in files}
    pairs = {(row["type_key"], row["correspondent_key"]): row["total"] for row in groups if row["kind"] == 0}
    candidates = []
    for row in groups:
        candidate = _candidate(row)
        if candidate and candidate["title"].casefold() not in titles:
            candidates.append((row, candidate))

    covered = _covered_candidates(db, owner_id, files, candidates)
    ranked = sorted(enumerate(candidates), key=lambda entry: _score(entry[1][0]), reverse=True)
    selected = []
    result = []
    for index, (row, candidate) in ranked:
        if index in covered or any(_similar(row, other, pairs) for other in selected):
            continue
        matches = preview(db, owner_id, None, candidate["rules_json"], limit=EXAMPLE_LIMIT)
        if matches["total"] < {0: 3, 1: 5, 2: 4}[row["kind"]]:
            continue
        selected.append(row)
        result.append(dict(candidate, document_count=matches["total"], examples=matches["items"]))
        if len(result) == SUGGESTION_LIMIT:
            break
    return result


def _score(row):
    # Reward a recurring sender across document types, while keeping large
    # single-type collections eligible without letting volume dominate.
    focus = 5 if row["kind"] == 2 and row["type_count"] > 1 else 2 if row["kind"] == 0 else 0
    return min(row["total"], 15) + focus, row["total"]


def _similar(left, right, pairs):
    type_keys = {row["type_key"] for row in (left, right) if row["type_key"] is not None}
    correspondent_keys = {row["correspondent_key"] for row in (left, right) if row["correspondent_key"] is not None}
    if len(type_keys) != 1 or len(correspondent_keys) != 1:
        return False
    overlap = pairs.get((next(iter(type_keys)), next(iter(correspondent_keys))), 0)
    return overlap * 5 >= max(left["total"], right["total"]) * 4
