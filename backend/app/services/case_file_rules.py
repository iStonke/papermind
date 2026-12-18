"""Effective document membership of case files.

A document belongs to a case file when it is linked manually, or when the
file's automatic rules match it and it was not excluded for that file. Rules
use the smart-folder query format and are evaluated live, so new and changed
documents are picked up without any background synchronisation.
"""
import logging
from uuid import UUID

from sqlalchemy import and_, column, false, func, literal, not_, select, table, true, union_all
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError
from app.models.correspondent import Correspondent
from app.models.document import Document
from app.services.smart_folder_query import SmartFolderQueryCompiler, validate_smart_folder_query

logger = logging.getLogger("papermind.case_files")

links = table("case_file_links", column("id", PgUUID(as_uuid=True)), column("owner_id", PgUUID(as_uuid=True)), column("file_id", PgUUID(as_uuid=True)),
              column("document_id", PgUUID(as_uuid=True)), column("correspondent_id", PgUUID(as_uuid=True)))
exclusions = table("case_file_exclusions", column("owner_id", PgUUID(as_uuid=True)),
                   column("file_id", PgUUID(as_uuid=True)), column("document_id", PgUUID(as_uuid=True)))

_compiler = SmartFolderQueryCompiler()


def normalize_rules(rules_json):
    """Validate rules in the smart-folder format; returns the normalized JSON."""
    return validate_smart_folder_query(rules_json)


def rule_filter(rules_json):
    """Compile rules to a document filter, or None when they cannot be used."""
    try:
        return _compiler.compile(rules_json)
    except BadRequestError as exc:
        logger.warning("case file rules skipped: %s", exc)
        return None


def _active(owner_id):
    return and_(Document.owner_id == owner_id, Document.is_deleted.is_(False))


def rule_matches(owner_id: UUID, file_id: UUID | None, rules_json, *, honour_exclusions=True):
    """Select active documents matching ``rules_json`` minus the file's exclusions."""
    condition = rule_filter(rules_json)
    if condition is None:
        return None
    stmt = select(Document.id.label("document_id")).where(_active(owner_id), condition)
    if honour_exclusions and file_id is not None:
        stmt = stmt.where(not_(select(exclusions.c.document_id).where(
            exclusions.c.owner_id == owner_id, exclusions.c.file_id == file_id,
            exclusions.c.document_id == Document.id).exists()))
    return stmt


def membership(owner_id: UUID, files):
    """Subquery (file_id, document_id, manual, automatic) without duplicates.

    ``files`` are mappings with ``id``, ``rules_enabled`` and ``rules_json``.
    Only active (not deleted) documents of the owner are included.
    """
    ids = [row["id"] for row in files]
    parts = [
        select(links.c.file_id.label("file_id"), links.c.document_id.label("document_id"),
               true().label("manual"), false().label("automatic"))
        .join(Document, Document.id == links.c.document_id)
        .where(links.c.owner_id == owner_id, links.c.file_id.in_(ids), _active(owner_id))
    ]
    for row in files:
        if not row["rules_enabled"] or not row["rules_json"]:
            continue
        matches = rule_matches(owner_id, row["id"], row["rules_json"])
        if matches is None:
            continue
        sub = matches.subquery()
        parts.append(select(literal(row["id"], PgUUID(as_uuid=True)).label("file_id"), sub.c.document_id,
                            false().label("manual"), true().label("automatic")))
    combined = union_all(*parts).subquery("raw_membership")
    return (
        select(combined.c.file_id, combined.c.document_id,
               func.bool_or(combined.c.manual).label("manual"),
               func.bool_or(combined.c.automatic).label("automatic"))
        .group_by(combined.c.file_id, combined.c.document_id)
        .subquery("membership")
    )


def origin(manual: bool, automatic: bool) -> str:
    return "both" if manual and automatic else "manual" if manual else "rule"


def _least(*values):
    present = [value for value in values if value is not None]
    return min(present) if present else None


def _greatest(*values):
    present = [value for value in values if value is not None]
    return max(present) if present else None


def attach_statistics(db: Session, owner_id: UUID, rows: list[dict], *, previews: int = 0) -> list[dict]:
    """Add document/participant counts and the derived period to summary rows.

    With ``previews`` > 0 each row also gets its newest documents as ``previews``.
    """
    if not rows:
        return rows
    member = membership(owner_id, rows)
    newest = {}
    if previews:
        ranked = (
            select(member.c.file_id, member.c.document_id,
                   func.coalesce(func.nullif(Document.display_name, ""), Document.original_filename).label("title"),
                   Document.document_date,
                   func.row_number().over(
                       partition_by=member.c.file_id,
                       order_by=(Document.document_date.desc().nullslast(), Document.created_at.desc(), Document.id),
                   ).label("rank"))
            .join(Document, Document.id == member.c.document_id)
            .subquery()
        )
        for row in db.execute(select(ranked).where(ranked.c.rank <= previews)
                              .order_by(ranked.c.file_id, ranked.c.rank)).mappings():
            newest.setdefault(row["file_id"], []).append(
                {"document_id": row["document_id"], "title": row["title"], "document_date": row["document_date"]})
    docs = db.execute(
        select(member.c.file_id, func.count().label("document_count"),
               func.count().filter(member.c.automatic & not_(member.c.manual)).label("automatic_count"),
               func.min(Document.document_date).label("first_date"),
               func.max(Document.document_date).label("last_date"))
        .join(Document, Document.id == member.c.document_id)
        .group_by(member.c.file_id)
    ).mappings()
    stats = {row["file_id"]: row for row in docs}

    senders = union_all(
        select(member.c.file_id, Document.correspondent_id.label("correspondent_id"))
        .join(Document, Document.id == member.c.document_id)
        .where(Document.correspondent_id.is_not(None)),
        select(links.c.file_id, links.c.correspondent_id)
        .where(links.c.owner_id == owner_id, links.c.file_id.in_([row["id"] for row in rows]),
               links.c.correspondent_id.is_not(None)),
    ).subquery()
    people = dict(db.execute(
        select(senders.c.file_id, func.count(func.distinct(senders.c.correspondent_id)))
        .group_by(senders.c.file_id)
    ).all())

    for row in rows:
        stat = stats.get(row["id"]) or {}
        row["document_count"] = int(stat.get("document_count") or 0)
        row["automatic_count"] = int(stat.get("automatic_count") or 0)
        row["participant_count"] = int(people.get(row["id"]) or 0)
        # Der Zeitraum ergibt sich nur noch aus Dokumenten und Ereignissen. Die alten
        # Spalten starts_on/ends_on bleiben bis zu ihrer Entfernung unbeachtet stehen.
        row["period_start"] = _least(stat.get("first_date"), row.pop("event_first", None))
        row["period_end"] = _greatest(stat.get("last_date"), row.pop("event_last", None))
        row.pop("starts_on", None)
        row.pop("ends_on", None)
        if previews:
            row["previews"] = newest.get(row["id"], [])
    return rows


def member_documents(db: Session, owner_id: UUID, file_row: dict, *, limit: int):
    """Effective documents of one file, newest first, with their origin."""
    member = membership(owner_id, [file_row])
    return db.execute(
        select(member.c.document_id, member.c.manual, member.c.automatic)
        .join(Document, Document.id == member.c.document_id)
        .order_by(Document.document_date.desc().nullslast(), Document.created_at.desc(), Document.id)
        .limit(limit)
    ).mappings().all()


def member_ids(db: Session, owner_id: UUID, file_row: dict) -> list[UUID]:
    member = membership(owner_id, [file_row])
    return list(db.scalars(select(member.c.document_id)))



def preview(db: Session, owner_id: UUID, file_id: UUID | None, rules_json, *, limit: int):
    """Live rule preview: matches outside exclusions, plus excluded/manual counts."""
    matches = rule_matches(owner_id, file_id, rules_json, honour_exclusions=False)
    if matches is None:
        return None
    m = matches.subquery()
    excluded = manual = false()
    if file_id is not None:
        excluded = select(exclusions.c.document_id).where(
            exclusions.c.owner_id == owner_id, exclusions.c.file_id == file_id,
            exclusions.c.document_id == m.c.document_id).exists()
        manual = select(links.c.id).where(
            links.c.owner_id == owner_id, links.c.file_id == file_id, links.c.document_id == m.c.document_id).exists()
    totals = db.execute(select(
        func.count().filter(not_(excluded)).label("total"),
        func.count().filter(excluded).label("excluded"),
        func.count().filter(and_(not_(excluded), manual)).label("manual"),
    ).select_from(m)).mappings().one()
    sender = func.coalesce(func.nullif(Correspondent.short_name, ""), Correspondent.name)
    items = db.execute(
        select(Document.id.label("document_id"),
               func.coalesce(func.nullif(Document.display_name, ""), Document.original_filename).label("title"),
               Document.document_date, sender.label("sender"), manual.label("manual"))
        .join(m, m.c.document_id == Document.id)
        .outerjoin(Correspondent, and_(Correspondent.id == Document.correspondent_id,
                                       Correspondent.owner_id == owner_id))
        .where(not_(excluded))
        .order_by(Document.document_date.desc().nullslast(), Document.created_at.desc(), Document.id)
        .limit(limit)
    ).mappings().all()
    return dict(totals, items=[dict(row) for row in items])
