"""Personal dossiers."""
from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db import get_db
from app.services.case_suggestions import CANDIDATES, CONTACTS, NOTES, rank
from app.services.case_files import CATEGORIES, SUMMARY, categories, valid_parent

router = APIRouter(prefix="/api/case-files", tags=["Dossiers"])


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class FileInput(Input):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=10000)
    category: str = "general"
    icon: str | None = None
    color: str | None = Field(default=None, pattern=r"^#[a-fA-F0-9]{6}$")
    closed: bool = False
    starts_on: date | None = None
    ends_on: date | None = None
    parent_id: UUID | None = None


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

    def touch(self, file_id):
        self.query("UPDATE case_files SET updated_at=now() WHERE id=:id AND owner_id=:owner", id=file_id)
        self.db.commit()

    def save(self, data, file_id=None):
        values = data.model_dump()
        if data.category not in CATEGORIES:
            raise HTTPException(422, "Unbekannte Kategorie.")
        _, icon, color = CATEGORIES[data.category]
        values["icon"] = data.icon or icon
        values["color"] = data.color or color
        if values["icon"] not in {entry[1] for entry in CATEGORIES.values()}:
            raise HTTPException(422, "Ungültiges Symbol.")
        if data.starts_on and data.ends_on and data.starts_on > data.ends_on:
            raise HTTPException(422, "Das Ende liegt vor dem Beginn.")
        if data.parent_id:
            # Serialize hierarchy changes so concurrent moves cannot create cycles.
            parents = {r.id: r.parent_id for r in self.query(
                "SELECT id, parent_id FROM case_files WHERE owner_id=:owner ORDER BY id FOR UPDATE")}
            if not valid_parent(parents, file_id, data.parent_id):
                raise HTTPException(422, "Ungültiges übergeordnetes Dossier.")
        if file_id is None:
            file_id = uuid4()
            self.query("""INSERT INTO case_files
                (id,owner_id,title,description,category,icon,color,closed,starts_on,ends_on,parent_id)
                VALUES (:id,:owner,:title,:description,:category,:icon,:color,:closed,:starts_on,:ends_on,:parent_id)
            """, id=file_id, **values)
        else:
            self.one("""UPDATE case_files SET title=:title, description=:description, category=:category,
                icon=:icon, color=:color, closed=:closed, starts_on=:starts_on, ends_on=:ends_on,
                parent_id=:parent_id, updated_at=now() WHERE owner_id=:owner AND id=:id RETURNING id
            """, id=file_id, **values)
        result = self.one(SUMMARY + " AND f.id=:id", id=file_id)
        self.db.commit()
        return result


@router.get("")
def overview(files: Files = Depends()):
    if files.db.scalar(text("SELECT to_regclass('public.case_files')")) is None:
        raise HTTPException(503, "Dossiers benötigen die Datenbankmigration 123.")
    return dict(categories=categories(), items=[dict(row) for row in files.query(
        SUMMARY + " ORDER BY f.updated_at DESC, f.id")])


@router.post("", status_code=201)
def create(body: FileInput, files: Files = Depends()):
    return files.save(body)


@router.get("/{file_id}")
def detail(file_id: UUID, files: Files = Depends()):
    item = files.one(SUMMARY + " AND f.id=:id", id=file_id)
    item["links"] = [dict(row) for row in files.query("""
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
        WHERE l.file_id=:id AND l.owner_id=:owner
          AND (l.document_id IS NULL OR d.id IS NOT NULL)
          AND (l.note_id IS NULL OR n.id IS NOT NULL)
          AND (l.correspondent_id IS NULL OR c.id IS NOT NULL)
          AND (l.related_id IS NULL OR r.id IS NOT NULL)
        ORDER BY d.document_date DESC NULLS LAST, n.created_at DESC NULLS LAST, title, l.id
    """, id=file_id)]
    item["events"] = [dict(row) for row in files.query("""
        SELECT * FROM case_file_events WHERE file_id=:id AND owner_id=:owner ORDER BY occurred_on DESC, id
    """, id=file_id)]
    return item


@router.get("/{file_id}/suggestions")
def suggestions(file_id: UUID, files: Files = Depends(),
                kind: Literal["document", "correspondent", "note"] = "document"):
    file = files.one("SELECT title, category, description FROM case_files WHERE id=:id AND owner_id=:owner",
                     id=file_id)
    sql = {"document": CANDIDATES, "correspondent": CONTACTS, "note": NOTES}[kind]
    return {"items": rank(file, files.query(sql, id=file_id), kind)}


@router.get("/{file_id}/choices/{kind}")
def choices(file_id: UUID, kind: Literal["document", "correspondent", "note", "related"],
            q: str = Query("", max_length=160), offset: int = Query(0, ge=0), files: Files = Depends()):
    files.one("SELECT id FROM case_files WHERE id=:id AND owner_id=:owner", id=file_id)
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
        ORDER BY t.day DESC NULLS LAST, lower(t.title), t.id LIMIT 41 OFFSET :offset
    """, id=file_id, term=q.strip(), offset=offset).all()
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


@router.delete("/{file_id}/{collection}/{entry_id}", status_code=204)
def remove_entry(file_id: UUID, collection: Literal["links", "events"], entry_id: UUID, files: Files = Depends()):
    files.lock(file_id)
    table = "case_file_links" if collection == "links" else "case_file_events"
    files.one(f"DELETE FROM {table} WHERE owner_id=:owner AND file_id=:file AND id=:id RETURNING id",
              file=file_id, id=entry_id)
    files.touch(file_id)
    return Response(status_code=204)
