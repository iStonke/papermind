"""Personal dossiers."""
import json
from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db import get_db
from app.core.errors import BadRequestError
from app.services.case_file_discovery import discover
from app.services.case_file_rules import (
    attach_statistics, member_documents, member_ids, normalize_rules, origin, preview,
)
from app.services.case_suggestions import CANDIDATES, CONTACTS, NOTES, rank
from app.services.case_files import CATEGORIES, SUMMARY, categories

# Detail responses list at most this many documents; counts always cover all.
DETAIL_DOCUMENTS = 500
# Newest documents per file shown as thumbnails in the overview.
PREVIEWS = 3
EXCLUSIONS = """
    SELECT x.document_id, x.created_at,
           coalesce(nullif(d.display_name,''), d.original_filename) AS title, d.document_date,
           coalesce(nullif(c.short_name,''), c.name) AS sender
    FROM case_file_exclusions x
    JOIN documents d ON d.id=x.document_id AND d.owner_id=:owner AND NOT d.is_deleted
    LEFT JOIN correspondents c ON c.id=d.correspondent_id AND c.owner_id=:owner
    WHERE x.file_id=:id AND x.owner_id=:owner
    ORDER BY x.created_at DESC, x.document_id
"""
View = Literal["overview", "timeline", "docs", "people", "notes", "last"]

router = APIRouter(prefix="/api/case-files", tags=["Dossiers"])


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class FileInput(Input):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=10000)
    category: str = "general"
    icon: str | None = None
    color: str | None = Field(default=None, pattern=r"^#[a-fA-F0-9]{6}$")
    # None keeps the stored value, so older clients do not reset automation.
    rules_enabled: bool | None = None
    rules_json: dict | None = None
    default_view: View | None = None


class RulePreviewInput(Input):
    rules_json: dict
    limit: int = Field(default=8, ge=1, le=50)


class FavoriteInput(Input):
    is_favorite: bool


class OrderInput(Input):
    ids: list[UUID] = Field(min_length=1, max_length=2000)


class ExclusionInput(Input):
    document_id: UUID


class EventInput(Input):
    title: str = Field(min_length=1, max_length=160)
    occurred_on: date
    body: str = Field(default="", max_length=10000)


class LinkInput(Input):
    kind: Literal["document", "correspondent", "note", "related"]
    target_id: UUID
    role: str = Field(default="", max_length=100)


class Files:
    def __init__(self, db: Session = Depends(get_db, scope="function"), user=Depends(get_current_user)):
        self.db = db
        self.owner = user.id

    def query(self, sql, **params):
        return self.db.execute(text(sql), dict(owner=self.owner, **params)).mappings()

    def one(self, sql, **params):
        row = self.query(sql, **params).first()
        if row is None:
            raise HTTPException(404, "Eintrag nicht gefunden.")
        return dict(row)

    def lock(self, file_id):
        self.one("SELECT id FROM case_files WHERE id=:id AND owner_id=:owner FOR UPDATE", id=file_id)

    def summaries(self, suffix="", previews=0, **params):
        rows = [dict(row) for row in self.query(SUMMARY + suffix, **params)]
        return attach_statistics(self.db, self.owner, rows, previews=previews)

    def summary(self, file_id):
        rows = self.summaries(" AND f.id=:id", id=file_id)
        if not rows:
            raise HTTPException(404, "Eintrag nicht gefunden.")
        return rows[0]

    def rules(self, file_id):
        return self.one("SELECT id, rules_enabled, rules_json FROM case_files WHERE id=:id AND owner_id=:owner",
                        id=file_id)

    def members(self, file_id):
        return [str(doc) for doc in member_ids(self.db, self.owner, self.rules(file_id))]

    def touch(self, file_id):
        self.query("UPDATE case_files SET updated_at=now() WHERE id=:id AND owner_id=:owner", id=file_id)
        self.db.commit()

    def save(self, data, file_id=None):
        values = data.model_dump()
        stored = {"rules_enabled": False, "rules_json": None, "default_view": "overview"}
        if file_id is not None:
            stored = self.one("""SELECT rules_enabled, rules_json, default_view FROM case_files
                WHERE id=:id AND owner_id=:owner FOR UPDATE""", id=file_id)
        for key in stored:
            if values[key] is None:
                values[key] = stored[key]
        if data.rules_json is not None:
            try:
                values["rules_json"] = normalize_rules(data.rules_json)
            except BadRequestError as exc:
                raise HTTPException(422, "Ungültige Regel: " + exc.message) from exc
        if values["rules_enabled"] and not values["rules_json"]:
            raise HTTPException(422, "Für die automatische Zuordnung fehlt eine Regel.")
        values["rules_json"] = json.dumps(values["rules_json"]) if values["rules_json"] is not None else None
        if data.category not in CATEGORIES:
            raise HTTPException(422, "Unbekannte Kategorie.")
        _, icon, color = CATEGORIES[data.category]
        values["icon"] = data.icon or icon
        values["color"] = data.color or color
        if values["icon"] not in {entry[1] for entry in CATEGORIES.values()}:
            raise HTTPException(422, "Ungültiges Symbol.")
        if file_id is None:
            file_id = uuid4()
            self.query("""INSERT INTO case_files
                (id,owner_id,title,description,category,icon,color,
                 rules_enabled,rules_json,default_view)
                VALUES (:id,:owner,:title,:description,:category,:icon,:color,
                        :rules_enabled,CAST(:rules_json AS jsonb),:default_view)
            """, id=file_id, **values)
        else:
            self.one("""UPDATE case_files SET title=:title, description=:description, category=:category,
                icon=:icon, color=:color,
                rules_enabled=:rules_enabled, rules_json=CAST(:rules_json AS jsonb),
                default_view=:default_view, updated_at=now() WHERE owner_id=:owner AND id=:id RETURNING id
            """, id=file_id, **values)
        result = self.summary(file_id)
        self.db.commit()
        return result


@router.get("")
def overview(files: Files = Depends()):
    if files.db.scalar(text("SELECT to_regclass('public.case_files')")) is None:
        raise HTTPException(503, "Dossiers benötigen die Datenbankmigration 123.")
    from app.services.case_file_summary import overview_status

    items = files.summaries(" ORDER BY f.sort_order NULLS LAST, f.updated_at DESC, f.id", previews=PREVIEWS)
    status = overview_status(files.db, files.owner)
    for item in items:
        item["status"] = status.get(str(item["id"]))
    return dict(categories=categories(), items=items)


@router.post("", status_code=201)
def create(body: FileInput, files: Files = Depends()):
    return files.save(body)


@router.get("/suggestions")
def suggest_dossiers(files: Files = Depends()):
    return {"items": discover(files.db, files.owner)}


@router.post("/rules/preview")
def preview_draft_rules(body: RulePreviewInput, files: Files = Depends()):
    return _rules_preview(body, files, None)


@router.post("/order", status_code=204)
def reorder(body: OrderInput, files: Files = Depends()):
    """Store a personal order: ``ids`` get positions 0..n in the given sequence."""
    if len(set(body.ids)) != len(body.ids):
        raise HTTPException(422, "Die Reihenfolge enthält Dossiers mehrfach.")
    known = {row.id for row in files.query(
        "SELECT id FROM case_files WHERE owner_id=:owner AND id = ANY(CAST(:ids AS uuid[])) FOR UPDATE",
        ids=[str(item) for item in body.ids])}
    if known != set(body.ids):
        raise HTTPException(404, "Eintrag nicht gefunden.")
    files.query("""UPDATE case_files f SET sort_order=o.position
        FROM unnest(CAST(:ids AS uuid[])) WITH ORDINALITY AS o(id, position)
        WHERE f.id=o.id AND f.owner_id=:owner""", ids=[str(item) for item in body.ids])
    files.db.commit()
    return Response(status_code=204)


@router.patch("/{file_id}")
def mark_favorite(file_id: UUID, body: FavoriteInput, files: Files = Depends()):
    """Toggle the favourite flag without touching ``updated_at``."""
    files.one("UPDATE case_files SET is_favorite=:fav WHERE owner_id=:owner AND id=:id RETURNING id",
              id=file_id, fav=body.is_favorite)
    files.db.commit()
    return {"id": file_id, "is_favorite": body.is_favorite}


@router.get("/{file_id}")
def detail(file_id: UUID, files: Files = Depends()):
    item = files.summary(file_id)
    members = member_documents(files.db, files.owner, item, limit=DETAIL_DOCUMENTS)
    meta = {row["document_id"]: dict(row) for row in files.query("""
        SELECT d.id AS document_id, coalesce(nullif(d.display_name,''), d.original_filename) AS title,
               d.document_date, d.document_type, d.correspondent_id AS sender_id,
               coalesce(nullif(c.short_name,''), c.name) AS sender, l.id AS link_id, l.role
        FROM documents d
        LEFT JOIN correspondents c ON c.id=d.correspondent_id AND c.owner_id=:owner
        LEFT JOIN case_file_links l ON l.document_id=d.id AND l.file_id=:id AND l.owner_id=:owner
        WHERE d.owner_id=:owner AND d.id = ANY(CAST(:docs AS uuid[]))
    """, id=file_id, docs=[str(row["document_id"]) for row in members])}
    documents = []
    for row in members:
        doc = meta.get(row["document_id"])
        if doc is None:
            continue
        link_id = doc.pop("link_id")
        documents.append(dict(
            doc, id=link_id if row["manual"] and link_id else f"rule:{row['document_id']}",
            owner_id=files.owner, file_id=file_id, correspondent_id=None, note_id=None, related_id=None,
            role=doc["role"] or "", origin=origin(row["manual"], row["automatic"]),
            note_created=None, note_text=None))
    item["documents_truncated"] = item["document_count"] > len(documents)
    item["exclusions"] = [dict(row) for row in files.query(EXCLUSIONS, id=file_id)]
    item["links"] = documents + [dict(row, origin="manual") for row in files.query("""
        SELECT l.*, coalesce(nullif(d.display_name,''), d.original_filename, nullif(n.title,''),
               r.title, CASE WHEN l.correspondent_id IS NOT NULL THEN c.name END, 'Ohne Titel') AS title,
               d.document_date, d.document_type, d.correspondent_id AS sender_id,
               coalesce(nullif(c.short_name,''), c.name) AS sender,
               n.created_at AS note_created, n.body_text AS note_text
        FROM case_file_links l
        LEFT JOIN documents d ON d.id=l.document_id AND d.owner_id=:owner AND NOT d.is_deleted
        LEFT JOIN note n ON n.id=l.note_id AND n.owner_id=:owner AND NOT n.is_deleted AND NOT n.is_template
        LEFT JOIN correspondents c ON c.id=coalesce(l.correspondent_id,d.correspondent_id) AND c.owner_id=:owner
        LEFT JOIN case_files r ON r.id=l.related_id AND r.owner_id=:owner
        WHERE l.file_id=:id AND l.owner_id=:owner AND l.document_id IS NULL
          AND (l.note_id IS NULL OR n.id IS NOT NULL)
          AND (l.correspondent_id IS NULL OR c.id IS NOT NULL)
          AND (l.related_id IS NULL OR r.id IS NOT NULL)
        ORDER BY d.document_date DESC NULLS LAST, n.created_at DESC NULLS LAST, title, l.id
    """, id=file_id)]
    item["events"] = [dict(row) for row in files.query("""
        SELECT * FROM case_file_events WHERE file_id=:id AND owner_id=:owner ORDER BY occurred_on DESC, id
    """, id=file_id)]
    return item


@router.get("/{file_id}/summary")
def read_summary(file_id: UUID, files: Files = Depends()):
    """Gespeicherter „Stand der Dinge“ samt Hinweis, ob er veraltet ist."""
    from app.services.case_file_summary import CaseFileSummaryService
    return CaseFileSummaryService(files.db, files.owner).read(file_id)


@router.post("/{file_id}/summary")
def create_summary(file_id: UUID, files: Files = Depends()):
    """Erstellt den „Stand der Dinge“ neu – ausschließlich mit dem lokalen Modell."""
    from app.services.case_file_summary import CaseFileSummaryService
    from app.services.note_ai import NoteAIProviderError
    try:
        return CaseFileSummaryService(files.db, files.owner).generate(file_id)
    except ValueError as exc:  # KI in den Einstellungen deaktiviert
        raise HTTPException(400, str(exc)) from exc
    except NoteAIProviderError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/{file_id}/briefing")
def read_briefing(file_id: UUID, files: Files = Depends()):
    """Briefing aus den Fakten: Kernsatz, Themen, Belege – und der Stand eines laufenden Durchgangs."""
    from app.services.case_file_briefing import CaseFileBriefingService
    return CaseFileBriefingService(files.db, files.owner).read(file_id)


@router.post("/{file_id}/briefing")
def request_briefing(file_id: UUID, files: Files = Depends()):
    """Fordert ein neues Briefing an (nur lokales Modell); der Worker schreibt es im Hintergrund."""
    from app.services.case_file_briefing import CaseFileBriefingService
    from app.services.note_ai import NoteAIProviderError
    try:
        return CaseFileBriefingService(files.db, files.owner).request(file_id)
    except ValueError as exc:  # KI in den Einstellungen deaktiviert
        raise HTTPException(400, str(exc)) from exc
    except NoteAIProviderError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{file_id}/facts")
def read_facts(file_id: UUID, files: Files = Depends()):
    """Belegte Zitate der Wissensbasis aus den Dokumenten dieses Dossiers."""
    from app.services.case_file_facts import CaseFileFactsService
    return CaseFileFactsService(files.db, files.owner).read(files.rules(file_id))


class FactInput(Input):
    key: str = Field(min_length=1, max_length=120)


@router.post("/{file_id}/facts/hidden")
def hide_fact(file_id: UUID, body: FactInput, files: Files = Depends()):
    """Fakt nur in diesem Dossier ausblenden."""
    from app.services.case_file_facts import CaseFileFactsService
    return CaseFileFactsService(files.db, files.owner).hide(files.rules(file_id), body.key)


@router.delete("/{file_id}/facts/hidden/{key}")
def show_fact(file_id: UUID, key: str, files: Files = Depends()):
    """Ausgeblendeten Fakt wieder anzeigen."""
    from app.services.case_file_facts import CaseFileFactsService
    return CaseFileFactsService(files.db, files.owner).show(files.rules(file_id), key)


@router.post("/{file_id}/facts/evaluate")
def evaluate_facts(file_id: UUID, files: Files = Depends()):
    """Noch nicht ausgewertete Dokumente dieses Dossiers jetzt auswerten lassen."""
    from app.services.case_file_facts import CaseFileFactsService
    return CaseFileFactsService(files.db, files.owner).evaluate(files.rules(file_id))


@router.post("/{file_id}/facts/retract")
def retract_fact(file_id: UUID, body: FactInput, files: Files = Depends()):
    """Fakt als falsch melden: Er wird in der Wissensbasis zurückgezogen."""
    from app.services.case_file_facts import CaseFileFactsService
    return CaseFileFactsService(files.db, files.owner).retract(files.rules(file_id), body.key)


@router.get("/{file_id}/suggestions")
def suggestions(file_id: UUID, files: Files = Depends(),
                kind: Literal["document", "correspondent", "note"] = "document"):
    file = files.one("SELECT title, category, description FROM case_files WHERE id=:id AND owner_id=:owner",
                     id=file_id)
    sql = {"document": CANDIDATES, "correspondent": CONTACTS, "note": NOTES}[kind]
    docs = files.members(file_id) if kind != "note" else []
    return {"items": rank(file, files.query(sql, id=file_id, docs=docs), kind)}


@router.get("/{file_id}/choices/{kind}")
def choices(file_id: UUID, kind: Literal["document", "correspondent", "note", "related"],
            q: str = Query("", max_length=160), offset: int = Query(0, ge=0), files: Files = Depends()):
    # Documents already in the file (manually or by rule) are not offered again.
    docs = files.members(file_id) if kind == "document" else []
    # Only the four fixed projections below are interpolated. Search terms are bound as data.
    projection = {
        "document": """SELECT d.id, coalesce(nullif(d.display_name,''),d.original_filename) AS title,
            d.document_date AS day, concat_ws(' · ',c.name,d.document_type) AS subtitle
            FROM documents d LEFT JOIN correspondents c ON c.id=d.correspondent_id AND c.owner_id=:owner
            WHERE d.owner_id=:owner AND NOT d.is_deleted""",
        "note": """SELECT id, coalesce(nullif(title,''),'Ohne Titel') AS title, created_at::date AS day,
            left(body_text,120) AS subtitle FROM note WHERE owner_id=:owner AND NOT is_deleted AND NOT is_template""",
        "correspondent": """SELECT id, name AS title, NULL::date AS day, short_name AS subtitle
            FROM correspondents WHERE owner_id=:owner""",
        "related": """SELECT id, title, NULL::date AS day, left(description,120) AS subtitle
            FROM case_files WHERE owner_id=:owner AND id<>:id""",
    }[kind]
    rows = files.query(f"""
        SELECT t.* FROM ({projection}) t
        WHERE strpos(lower(concat_ws(' ',t.title,t.subtitle)), lower(:term)) > 0
        AND NOT EXISTS (SELECT 1 FROM case_file_links l
            WHERE l.file_id=:id AND l.owner_id=:owner AND l.{kind}_id=t.id)
        AND NOT t.id = ANY(CAST(:docs AS uuid[]))
        ORDER BY t.day DESC NULLS LAST, lower(t.title), t.id LIMIT 41 OFFSET :offset
    """, id=file_id, term=q.strip(), offset=offset, docs=docs).all()
    return dict(items=[dict(row) for row in rows[:40]], has_more=len(rows) > 40)


@router.put("/{file_id}")
def replace(file_id: UUID, body: FileInput, files: Files = Depends()):
    return files.save(body, file_id)


@router.delete("/{file_id}", status_code=204)
def remove(file_id: UUID, files: Files = Depends()):
    files.one("DELETE FROM case_files WHERE owner_id=:owner AND id=:id RETURNING id", id=file_id)
    files.db.commit()
    return Response(status_code=204)


@router.post("/{file_id}/links", status_code=201)
def link(file_id: UUID, body: LinkInput, files: Files = Depends()):
    table = {"document": "documents", "correspondent": "correspondents",
             "note": "note", "related": "case_files"}[body.kind]
    if body.kind == "related" and body.target_id == file_id:
        raise HTTPException(422, "Ein Dossier kann sich nicht selbst verknüpfen.")
    files.lock(file_id)
    active = " AND NOT is_deleted" if body.kind in ("document", "note") else ""
    if body.kind == "note":
        active += " AND NOT is_template"
    files.one(f"SELECT id FROM {table} WHERE owner_id=:owner AND id=:target{active} FOR KEY SHARE",
              target=body.target_id)
    column = body.kind + "_id"
    if body.kind == "document":
        files.query("DELETE FROM case_file_exclusions WHERE owner_id=:owner AND file_id=:file AND document_id=:doc",
                    file=file_id, doc=body.target_id)
    result = files.one(f"""INSERT INTO case_file_links (id,owner_id,file_id,{column},role)
        VALUES (:id,:owner,:file,:target,:role)
        ON CONFLICT (file_id,{column}) DO UPDATE SET role=excluded.role RETURNING *
    """, id=uuid4(), file=file_id, target=body.target_id, role=body.role)
    files.touch(file_id)
    return result


@router.post("/{file_id}/events", status_code=201)
def add_event(file_id: UUID, body: EventInput, files: Files = Depends()):
    files.lock(file_id)
    result = files.one("""INSERT INTO case_file_events (id,owner_id,file_id,title,occurred_on,body)
        VALUES (:id,:owner,:file,:title,:occurred_on,:body) RETURNING *
    """, id=uuid4(), file=file_id, **body.model_dump())
    files.touch(file_id)
    return result


@router.put("/{file_id}/events/{event_id}")
def edit_event(file_id: UUID, event_id: UUID, body: EventInput, files: Files = Depends()):
    files.lock(file_id)
    result = files.one("""UPDATE case_file_events SET title=:title, occurred_on=:occurred_on, body=:body
        WHERE owner_id=:owner AND file_id=:file AND id=:id RETURNING *
    """, id=event_id, file=file_id, **body.model_dump())
    files.touch(file_id)
    return result


@router.post("/{file_id}/rules/preview")
def preview_rules(file_id: UUID, body: RulePreviewInput, files: Files = Depends()):
    """Live preview of rule matches; exclusions and manual links are reported separately."""
    files.one("SELECT id FROM case_files WHERE id=:id AND owner_id=:owner", id=file_id)
    return _rules_preview(body, files, file_id)


def _rules_preview(body: RulePreviewInput, files: Files, file_id: UUID | None):
    try:
        rules = normalize_rules(body.rules_json)
    except BadRequestError as exc:
        raise HTTPException(422, "Ungültige Regel: " + exc.message) from exc
    result = preview(files.db, files.owner, file_id, rules, limit=body.limit)
    if result is None:
        raise HTTPException(422, "Die Regel kann nicht ausgewertet werden.")
    return result


@router.get("/{file_id}/exclusions")
def list_exclusions(file_id: UUID, files: Files = Depends()):
    files.one("SELECT id FROM case_files WHERE id=:id AND owner_id=:owner", id=file_id)
    return {"items": [dict(row) for row in files.query(EXCLUSIONS, id=file_id)]}


@router.post("/{file_id}/exclusions", status_code=201)
def exclude(file_id: UUID, body: ExclusionInput, files: Files = Depends()):
    """Keep a document out of this file; a manual assignment is removed as well."""
    files.lock(file_id)
    files.one("SELECT id FROM documents WHERE owner_id=:owner AND id=:doc AND NOT is_deleted FOR KEY SHARE",
              doc=body.document_id)
    files.query("DELETE FROM case_file_links WHERE owner_id=:owner AND file_id=:file AND document_id=:doc",
                file=file_id, doc=body.document_id)
    files.query("""INSERT INTO case_file_exclusions (id,owner_id,file_id,document_id)
        VALUES (:id,:owner,:file,:doc) ON CONFLICT (file_id,document_id) DO NOTHING
    """, id=uuid4(), file=file_id, doc=body.document_id)
    files.touch(file_id)
    return {"document_id": body.document_id}


@router.delete("/{file_id}/{collection}/{entry_id}", status_code=204)
def remove_entry(file_id: UUID, collection: Literal["links", "events", "exclusions"], entry_id: UUID,
                 files: Files = Depends()):
    """Remove a link or event by id, or lift the exclusion of a document id."""
    files.lock(file_id)
    table, key = {"links": ("case_file_links", "id"), "events": ("case_file_events", "id"),
                  "exclusions": ("case_file_exclusions", "document_id")}[collection]
    files.one(f"DELETE FROM {table} WHERE owner_id=:owner AND file_id=:file AND {key}=:id RETURNING id",
              file=file_id, id=entry_id)
    files.touch(file_id)
    return Response(status_code=204)
