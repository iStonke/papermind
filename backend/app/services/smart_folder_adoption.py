"""Smart folders move into dossiers.

Migration 127 adopts every folder as a dossier with the same rules. This
service repeats that step for folders added or orphaned since, compares both
sides document by document and retires the folders once everything matches.
Retired folders are hidden, not deleted, so the step can be undone.
"""
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.services.case_file_rules import membership, rule_matches

# Same statement as alembic/versions/127_smart_folder_adoption.py, limited to one owner.
ADOPT = text("""
    WITH source AS (
        SELECT id, owner_id, gen_random_uuid() AS file_id, name, is_pinned, query_json, created_at
        FROM smart_folders
        WHERE owner_id = :owner AND case_file_id IS NULL AND retired_at IS NULL
        FOR UPDATE
    ), created AS (
        INSERT INTO case_files (id, owner_id, title, category, icon, color, rules_enabled, rules_json,
                                default_view, is_favorite, created_at, updated_at)
        SELECT file_id, owner_id, left(btrim(name), 160), 'general', 'mdi-folder-outline', '#5B6E9A',
               true, query_json, 'docs', is_pinned, created_at, now()
        FROM source
        RETURNING id
    )
    UPDATE smart_folders folder SET case_file_id = source.file_id
    FROM source WHERE folder.id = source.id AND source.file_id IN (SELECT id FROM created)
""")

FOLDERS = text("""
    SELECT s.id, s.name, s.query_json, s.case_file_id, s.retired_at,
           f.title AS file_title, f.rules_enabled, f.rules_json
    FROM smart_folders s LEFT JOIN case_files f ON f.id = s.case_file_id AND f.owner_id = s.owner_id
    WHERE s.owner_id = :owner
    ORDER BY s.is_pinned DESC, lower(s.name), s.created_at
""")

SAMPLE = 5


def adopt(db: Session, owner: UUID) -> int:
    """Create dossiers for active folders that have none (new or dossier deleted)."""
    return db.execute(ADOPT, {"owner": owner}).rowcount or 0


def _folder_documents(db: Session, owner: UUID, query_json) -> set[UUID] | None:
    matches = rule_matches(owner, None, query_json)
    return None if matches is None else set(db.scalars(matches))


def _titles(db: Session, owner: UUID, ids: set[UUID]) -> dict[UUID, str]:
    if not ids:
        return {}
    rows = db.execute(text("""
        SELECT id, COALESCE(NULLIF(btrim(display_name), ''), original_filename) AS title
        FROM documents WHERE owner_id = :owner AND id = ANY(CAST(:ids AS uuid[]))
    """), {"owner": owner, "ids": [str(i) for i in ids]})
    return {row.id: row.title for row in rows}


def status(db: Session, owner: UUID) -> dict:
    """Compare each active folder with its dossier: same documents, not only the same count."""
    rows = [dict(row) for row in db.execute(FOLDERS, {"owner": owner}).mappings()]
    active = [row for row in rows if row["retired_at"] is None]
    files = [dict(id=row["case_file_id"], rules_enabled=row["rules_enabled"], rules_json=row["rules_json"])
             for row in active if row["file_title"] is not None]
    members: dict[UUID, set[UUID]] = {}
    if files:
        member = membership(owner, files)
        for file_id, document_id in db.execute(select(member.c.file_id, member.c.document_id)):
            members.setdefault(file_id, set()).add(document_id)

    items, samples = [], set()
    for row in active:
        folder_docs = _folder_documents(db, owner, row["query_json"])
        item = dict(folder_id=row["id"], name=row["name"], case_file_id=row["case_file_id"],
                    case_file_title=row["file_title"], folder_count=None if folder_docs is None else len(folder_docs),
                    file_count=None, missing=[], extra=[], missing_count=0, extra_count=0)
        if folder_docs is None:
            item["state"] = "invalid"
        elif row["file_title"] is None:
            item["state"] = "unadopted"
        else:
            file_docs = members.get(row["case_file_id"], set())
            missing, extra = folder_docs - file_docs, file_docs - folder_docs
            item.update(file_count=len(file_docs), missing_count=len(missing), extra_count=len(extra),
                        missing=sorted(missing)[:SAMPLE], extra=sorted(extra)[:SAMPLE],
                        state="ok" if not missing and not extra else "mismatch")
            samples.update(item["missing"] + item["extra"])
        items.append(item)

    titles = _titles(db, owner, samples)
    for item in items:
        for key in ("missing", "extra"):
            item[key] = [dict(document_id=doc, title=titles.get(doc, "")) for doc in item[key]]
    return dict(items=items, active=len(active), retired=len(rows) - len(active),
                matching=sum(item["state"] == "ok" for item in items),
                complete=bool(active) and all(item["state"] == "ok" for item in items))


def retire(db: Session, owner: UUID) -> dict:
    """Hide all folders, but only while every folder matches its dossier."""
    # Lock the owner's folders so no edit slips in between the check and the update.
    db.execute(text("SELECT id FROM smart_folders WHERE owner_id = :owner FOR UPDATE"), {"owner": owner})
    current = status(db, owner)
    if not current["complete"]:
        raise ConflictError("Die Ordner stimmen noch nicht mit ihren Dossiers überein.",
                            details={"matching": current["matching"], "active": current["active"]})
    db.execute(text("UPDATE smart_folders SET retired_at = now() WHERE owner_id = :owner AND retired_at IS NULL"),
               {"owner": owner})
    return status(db, owner)


def restore(db: Session, owner: UUID) -> dict:
    db.execute(text("UPDATE smart_folders SET retired_at = NULL WHERE owner_id = :owner"), {"owner": owner})
    return status(db, owner)
