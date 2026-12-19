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

from sqlalchemy import text

from app.services.case_file_rules import member_ids
from app.services.settings import SettingsService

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
        fact = facts.get(norm)
        if fact is None:
            quote_hash = row["quote_hash"] or hashlib.sha256(norm.encode()).hexdigest()
            facts[norm] = {
                "key": f"{row['document_id']}:{quote_hash}",
                "text": value,
                "kind": kind_of(value),
                "subject": " ".join(str(row["subject"] or "").split()) or None,
                "claim_id": str(row["id"]),
                "sources": [source],
            }
        elif source["id"] not in {item["id"] for item in fact["sources"]}:
            fact["sources"].append(source)
    return list(facts.values())


class CaseFileFactsService:
    def __init__(self, db, owner_id):
        self.db = db
        self.owner = owner_id

    def _scalar(self, sql, **params):
        return self.db.execute(text(sql), dict(owner=self.owner, **params)).scalar()

    def read(self, file_row):
        ids = [str(doc) for doc in member_ids(self.db, self.owner, file_row)]
        wiki = SettingsService(self.db, self.owner).get_settings().wiki
        if not ids:
            facts, evaluated = [], 0
        else:
            rows = self.db.execute(text(FACTS), {"owner": self.owner, "ids": ids}).mappings().all()
            facts = collect(rows)
            evaluated = self._scalar(EVALUATED, ids=ids) or 0
        return {
            "facts": facts,
            "coverage": {"documents": len(ids), "evaluated": evaluated, "pending": max(len(ids) - evaluated, 0)},
            "wiki_enabled": bool(wiki.enabled and wiki.llm_claim_extraction),
        }
