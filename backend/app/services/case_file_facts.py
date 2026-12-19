"""„Fakten“ eines Dossiers: belegte Zitate aus der Wissensbasis.

Es entsteht nichts Neues: Der Wissensaufbau entnimmt jedem Dokument wörtliche
Zitate (``wiki_claims`` mit ``predicate = 'source_quote'``), die der
WikiTrustValidator gegen den Text prüft. Hier werden sie nur für die Dokumente
eines Dossiers gesammelt, von Rauschen befreit und nach Art gruppiert – per
Muster, nicht per KI. Metadaten-Aussagen (Absender, Datum, Betrag …) stehen
ohnehin an jedem Dokument und bleiben draußen.
"""
import hashlib
import re
from collections import OrderedDict

from fastapi import HTTPException
from sqlalchemy import text

from app.schemas.wiki import WikiClaimRetractRequest
from app.services.case_file_rules import member_ids
from app.services.settings import SettingsService
from app.services.wiki import WikiService

# Rauschen: Einzelwörter („möglich“), kurze Seitenköpfe („SEITE DREI (C)“) und
# unsichere Entnahmen fallen heraus. Kurze Beträge oder Daten („3x 48,- €“) bleiben.
MIN_WORDS = 2
MIN_CHARS = 15
MIN_CONFIDENCE = 0.7

KINDS = ("amount", "date", "reference", "other")
MONTHS = "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"
# Auch zusammengeklebte OCR-Beträge wie „Gesamt150,00EUR“.
AMOUNT = re.compile(r"€|(?<![A-Za-zÄÖÜäöüß])EUR(?![A-Za-z])|(?<![\d.,])\d{1,3}(?:\.\d{3})*,(?:\d{2}|-)(?!\d)",
                    re.IGNORECASE)
DATE = re.compile(rf"\b\d{{1,2}}\.\s?\d{{1,2}}\.\s?(?:\d{{4}}|\d{{2}})\b|\b\d{{1,2}}\.\s*(?:{MONTHS})\b|\b(?:{MONTHS})\s+\d{{4}}\b")
# Kennungen: „Rechnungsnummer“, „Kundennr.“, „Aktenzeichen“, IBAN, lange Ziffernfolgen.
# Ein bloßes „Nr. 14“ (Gesetzesstelle) zählt nicht.
REFERENCE = re.compile(
    r"\b\w{3,}(?:nummer|nr\.?)(?=\W|$)|\bAktenzeichen\b|\bAz\.|\bIBAN\b|\bKennzeichen\b|\b\d{6,}\b|\b[A-Z]{2}\d{2}(?:\s?\d{4}){2,}",
    re.IGNORECASE,
)

FACTS = """
    SELECT c.id, c.text, c.subject, c.confidence, c.source_document_id AS document_id,
           e.page_from, e.quote_hash, e.start_offset,
           coalesce(nullif(d.display_name, ''), d.original_filename) AS title, d.document_date
    FROM wiki_claims c
    JOIN documents d ON d.id = c.source_document_id AND d.owner_id = :owner AND NOT d.is_deleted
    LEFT JOIN LATERAL (
        SELECT page_from, quote_hash, start_offset FROM wiki_claim_evidence
        WHERE claim_id = c.id AND owner_id = :owner AND support_role = 'supports'
        ORDER BY created_at, id LIMIT 1
    ) e ON true
    WHERE c.owner_id = :owner AND c.status = 'active' AND c.claim_type = 'fact'
      AND c.predicate = 'source_quote' AND c.source_document_id = ANY(CAST(:ids AS uuid[]))
"""
HIDDEN = "SELECT fact_key FROM case_file_hidden_facts WHERE owner_id = :owner AND file_id = :file"
# Schlüssel eines Belegs: Dokument und SHA-256 des Zitats (bzw. des normalisierten Texts).
KEY = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:[0-9a-f]{64}$")
RETRACT_REASON = "Im Dossier als falsch gemeldet"
EVALUATED = """
    SELECT count(DISTINCT source_document_id) FROM wiki_pages
    WHERE owner_id = :owner AND kind = 'source' AND status IN ('active', 'needs_review')
      AND source_document_id = ANY(CAST(:ids AS uuid[]))
"""


def kind_of(value):
    """Art eines Fakts nach Rangfolge Betrag → Termin → Kennung → Weitere."""
    if AMOUNT.search(value):
        return "amount"
    if DATE.search(value):
        return "date"
    if REFERENCE.search(value):
        return "reference"
    return "other"


def is_noise(value, confidence, kind=None):
    if confidence is not None and confidence < MIN_CONFIDENCE:
        return True
    if len(value.split()) < MIN_WORDS:
        return True
    return len(value) < MIN_CHARS and (kind or kind_of(value)) == "other"


def normalized(value):
    return " ".join(re.sub(r"[^\w€%]+", " ", value.casefold()).split())


def _sort_key(row):
    day = row["document_date"]
    # Neuere Dokumente zuerst, im Dokument nach Seite und Stelle.
    return (day is None, -(day.toordinal()) if day else 0, str(row["document_id"]),
            row["page_from"] or 0, row["start_offset"] or 0)


def collect(rows):
    """Datenbankzeilen → Fakten: Rauschen weg, gleiche Zitate zusammengeführt."""
    facts = OrderedDict()
    for row in sorted(rows, key=_sort_key):
        value = " ".join(str(row["text"] or "").split())
        if not value or is_noise(value, row["confidence"]):
            continue
        source = {"id": str(row["document_id"]), "title": row["title"] or "Ohne Titel",
                  "date": row["document_date"].isoformat() if row["document_date"] else None,
                  "page": row["page_from"]}
        norm = normalized(value)
        key = f"{row['document_id']}:{row['quote_hash'] or hashlib.sha256(norm.encode()).hexdigest()}"
        fact = facts.get(norm)
        if fact is None:
            facts[norm] = fact = {
                "key": key,
                "text": value,
                "kind": kind_of(value),
                "subject": " ".join(str(row["subject"] or "").split()) or None,
                # Dasselbe Zitat in mehreren Dokumenten: Ausblenden und Melden wirken auf alle Belege.
                "keys": [],
                "claim_ids": [],
                "sources": [],
                "hidden": False,
            }
        if key not in fact["keys"]:
            fact["keys"].append(key)
        fact["claim_ids"].append(str(row["id"]))
        if source["id"] not in {item["id"] for item in fact["sources"]}:
            fact["sources"].append(source)
    return list(facts.values())


class CaseFileFactsService:
    def __init__(self, db, owner_id):
        self.db = db
        self.owner = owner_id

    def _scalar(self, sql, **params):
        return self.db.execute(text(sql), dict(owner=self.owner, **params)).scalar()

    def _facts(self, file_row):
        ids = [str(doc) for doc in member_ids(self.db, self.owner, file_row)]
        if not ids:
            return ids, [], 0
        rows = self.db.execute(text(FACTS), {"owner": self.owner, "ids": ids}).mappings().all()
        hidden = {row[0] for row in self.db.execute(text(HIDDEN), {"owner": self.owner, "file": file_row["id"]})}
        facts = collect(rows)
        for fact in facts:
            fact["hidden"] = any(key in hidden for key in fact["keys"])
        return ids, facts, self._scalar(EVALUATED, ids=ids) or 0

    def read(self, file_row):
        ids, facts, evaluated = self._facts(file_row)
        wiki = SettingsService(self.db, self.owner).get_settings().wiki
        return {
            "facts": facts,
            "coverage": {"documents": len(ids), "evaluated": evaluated, "pending": max(len(ids) - evaluated, 0)},
            "wiki_enabled": bool(wiki.enabled and wiki.llm_claim_extraction),
        }

    def _fact(self, file_row, key):
        """Fakt dieses Dossiers zu einem Belegschlüssel – fremde Schlüssel gibt es nicht."""
        if not KEY.match(key or ""):
            raise HTTPException(422, "Ungültiger Fakt.")
        fact = next((fact for fact in self._facts(file_row)[1] if key in fact["keys"]), None)
        if fact is None:
            raise HTTPException(404, "Dieser Fakt gehört nicht (mehr) zum Dossier.")
        return fact

    def hide(self, file_row, key):
        """Nur in diesem Dossier ausblenden; die Wissensbasis bleibt unverändert."""
        for fact_key in self._fact(file_row, key)["keys"]:
            self.db.execute(text("""INSERT INTO case_file_hidden_facts (owner_id, file_id, fact_key)
                                    VALUES (:owner, :file, :key) ON CONFLICT DO NOTHING"""),
                            {"owner": self.owner, "file": file_row["id"], "key": fact_key})
        self.db.commit()
        return self.read(file_row)

    def show(self, file_row, key):
        """Ausblenden zurücknehmen – auch für Fakten, die es nicht mehr gibt."""
        if not KEY.match(key or ""):
            raise HTTPException(422, "Ungültiger Fakt.")
        fact = next((fact for fact in self._facts(file_row)[1] if key in fact["keys"]), None)
        self.db.execute(text("""DELETE FROM case_file_hidden_facts WHERE owner_id = :owner AND file_id = :file
                                AND fact_key = ANY(CAST(:keys AS text[]))"""),
                        {"owner": self.owner, "file": file_row["id"], "keys": fact["keys"] if fact else [key]})
        self.db.commit()
        return self.read(file_row)

    def retract(self, file_row, key):
        """Als falsch melden: zieht jede Aussage dieses Zitats in der Wissensbasis zurück."""
        fact = self._fact(file_row, key)
        wiki = WikiService(self.db, self.owner)
        retracted = 0
        for claim_id in fact["claim_ids"]:
            revision = self._scalar("""SELECT p.current_revision_id FROM wiki_claims c
                                       JOIN wiki_pages p ON p.id = c.page_id AND p.owner_id = :owner
                                       WHERE c.id = :claim AND c.owner_id = :owner AND c.status = 'active'""",
                                    claim=claim_id)
            if revision is None:
                continue
            wiki.retract_claim(claim_id, WikiClaimRetractRequest(expected_revision_id=revision, reason=RETRACT_REASON),
                               commit=False)
            retracted += 1
        if not retracted:
            self.db.rollback()
            raise HTTPException(409, "Der Fakt konnte in der Wissensbasis nicht zurückgezogen werden.")
        self.db.commit()
        return self.read(file_row)
