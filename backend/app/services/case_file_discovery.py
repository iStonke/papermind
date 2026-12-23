"""Discover a small set of editable dossier rules from assigned document metadata."""

from sqlalchemy import func, literal, select, text, union_all

from app.services.case_file_rules import membership, normalize_rules, preview, rule_matches

SUGGESTION_LIMIT = 4
EXAMPLE_LIMIT = 3

# Strip file extensions and trailing dates from titles while retaining
# arbitrary numbers such as account or contract identifiers.
CANDIDATES = """
    WITH metadata AS (
        SELECT nullif(d.document_type, '') AS type_name,
               c.name AS correspondent_name, nullif(c.short_name, '') AS short_name,
               btrim(regexp_replace(
                   regexp_replace(coalesce(d.display_name, d.original_filename),
                                  '[.](pdf|jpe?g|png|tiff?|docx?|xlsx?|odt|txt)$', '', 'i'),
                   '[-–—_[:space:]]+((19|20)[0-9]{2}([-_.](0[1-9]|1[0-2])([-_.](0[1-9]|[12][0-9]|3[01]))?)?|'
                   '((januar|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember)[-_[:space:]]+'
                   '|(0?[1-9]|1[0-2])[/.])(19|20)[0-9]{2}|'
                   '(0?[1-9]|[12][0-9]|3[01])[.](0?[1-9]|1[0-2])[.](19|20)[0-9]{2})$', '', 'i'
               )) AS title_name
        FROM documents d
        LEFT JOIN correspondents c ON c.id=d.correspondent_id AND c.owner_id=:owner
        WHERE d.owner_id=:owner AND NOT d.is_deleted
    ), labels AS (
        SELECT type_name, correspondent_name, short_name,
               CASE WHEN title_name ~ '[[:alpha:]]' AND length(title_name)>=4
                     AND lower(title_name) NOT IN ('scan', 'document', 'dokument', 'datei', 'image')
                    THEN title_name END AS title_name
        FROM metadata
    ), groups AS (
        SELECT lower(type_name) AS type_key, lower(correspondent_name) AS correspondent_key,
               lower(title_name) AS title_key,
               min(type_name) AS type_name, min(correspondent_name) AS correspondent_name,
               min(title_name COLLATE "C") AS title_name, min(short_name) AS short_name, count(*) AS total,
               count(DISTINCT lower(type_name)) AS type_count,
               count(DISTINCT lower(correspondent_name)) AS correspondent_count,
               CASE grouping(lower(type_name), lower(correspondent_name), lower(title_name))
                   WHEN 1 THEN 'type_correspondent'
                   WHEN 3 THEN 'type'
                   WHEN 4 THEN 'title_correspondent'
                   WHEN 5 THEN 'correspondent'
                   WHEN 6 THEN 'title'
               END AS kind
        FROM labels
        GROUP BY GROUPING SETS ((lower(type_name), lower(correspondent_name)),
                               (lower(type_name)), (lower(correspondent_name)),
                               (lower(title_name)), (lower(title_name), lower(correspondent_name)))
    ), eligible AS (
        SELECT *, CASE kind WHEN 'type' THEN 5 WHEN 'correspondent' THEN 4 ELSE 3 END AS minimum
        FROM groups
        WHERE (kind NOT IN ('type', 'type_correspondent') OR type_key IS NOT NULL)
          AND (kind NOT IN ('correspondent', 'type_correspondent', 'title_correspondent') OR correspondent_key IS NOT NULL)
          AND (kind NOT IN ('title', 'title_correspondent') OR title_key IS NOT NULL)
    ), ranked AS (
        SELECT *, row_number() OVER (PARTITION BY kind ORDER BY
            (kind='correspondent' AND type_count>1) DESC, total DESC, type_key, correspondent_key, title_key) AS position
        FROM eligible WHERE total>=minimum
    )
    SELECT * FROM ranked WHERE position<=10 ORDER BY kind, position
"""


def _candidate(group):
    # GROUPING SETS supplies aggregate labels even for omitted keys.
    document_type = group["type_name"] if group["type_key"] is not None else None
    correspondent = group["correspondent_name"] if group["correspondent_key"] is not None else None
    document_title = group["title_name"] if group["title_key"] is not None else None
    values = (("title", "starts_with", document_title), ("document_type", "equals", document_type),
              ("correspondent", "equals", correspondent))
    rules = []
    for field, op, value in values:
        if value is not None:
            # The editor normalizes whitespace, so irregular labels would
            # produce rules that do not match the discovered documents.
            if not value or value != " ".join(value.split()):
                return None
            rules.append(dict(field=field, op=op, value=value))

    name = group["short_name"] or correspondent
    if document_title and correspondent:
        title = document_title if name.casefold() in document_title.casefold() else f"{document_title} – {name}"
        reason = f"Wiederkehrender Dokumentname „{document_title}“ bei {name}"
    elif document_title:
        title = document_title
        reason = f"Wiederkehrender Dokumentname „{document_title}“"
    elif document_type and correspondent:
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
    sizes = {_keys(row): row["total"] for row in groups}
    candidates = []
    for row in groups:
        candidate = _candidate(row)
        if candidate and candidate["title"].casefold() not in titles:
            candidates.append((row, candidate))

    covered = _covered_candidates(db, owner_id, files, candidates)
    ranked = sorted(enumerate(candidates), key=lambda entry: _score(entry[1][0]), reverse=True)
    selected = []
    # Reserve one slot for a viable title series, even with many large senders.
    by_title = [entry for entry in ranked if entry[1][0]["title_key"] is not None]
    checked = set(covered)
    result = []
    for pool, limit in ((by_title, 1), (ranked, SUGGESTION_LIMIT)):
        for index, (row, candidate) in pool:
            title_key = candidate["title"].casefold()
            if index in checked or title_key in titles or any(_similar(row, other, sizes) for other in selected):
                continue
            checked.add(index)
            matches = preview(db, owner_id, None, candidate["rules_json"], limit=EXAMPLE_LIMIT)
            total = matches["total"]
            if total < row["minimum"]:
                continue
            # A prefix rule should mostly find documents of the discovered
            # series, even when unrelated titles start with the same letters.
            if row["title_key"] is not None and row["total"] * 5 < total * 4:
                continue
            selected.append(row)
            titles.add(title_key)
            result.append((_score(row), dict(candidate, document_count=total, examples=matches["items"])))
            if len(result) == limit:
                break
    return [candidate for _, candidate in sorted(result, key=lambda entry: entry[0], reverse=True)]


def _score(row):
    # Reward a recurring sender across document types, while keeping large
    # single-type collections eligible without letting volume dominate.
    focus = {"title_correspondent": 4, "title": 3, "type_correspondent": 2}.get(row["kind"], 0)
    if row["kind"] == "correspondent" and row["type_count"] > 1:
        focus = 5
    return min(row["total"], 15) + focus, row["total"]


def _keys(row):
    return row["type_key"], row["correspondent_key"], row["title_key"]


def _similar(left, right, sizes):
    key = []
    for first, second in zip(_keys(left), _keys(right)):
        if first is not None and second is not None and first != second:
            return False
        key.append(first or second)
    overlap = sizes.get(tuple(key), 0)
    return overlap * 5 >= max(left["total"], right["total"]) * 4
