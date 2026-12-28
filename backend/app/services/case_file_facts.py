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
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import text

from app.schemas.wiki import WikiClaimRetractRequest
from app.services import background_schedule, wiki_quotes
from app.services.case_file_rules import member_ids
from app.services.settings import SettingsService
from app.services.wiki import WikiService
from app.services.wiki_extraction import WIKI_EXTRACTION_PROMPT_VERSION as PROMPT_VERSION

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
    SELECT c.id, c.text, c.subject, c.label, c.object_text AS value, c.confidence, c.source_document_id AS document_id,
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
# Ausgewertet heißt: Das lokale Modell hat den aktuellen Text durchgesehen (Lauf
# „Fakten entnehmen“). Eine Quellseite allein genügt nicht – sie entsteht auch ohne KI.
COVERAGE = f"""
    SELECT count(*) FILTER (WHERE current AND q.status = 'ok') AS evaluated,
           count(*) FILTER (WHERE current AND q.status = 'failed') AS failed,
           count(*) FILTER (WHERE NOT has_text) AS no_text,
           count(*) FILTER (WHERE has_text AND requested AND NOT (current AND q.status = 'ok')) AS requested,
           (array_agg(q.last_error ORDER BY q.attempted_at DESC)
                FILTER (WHERE current AND q.status = 'failed'))[1] AS last_error
    FROM documents d
    LEFT JOIN wiki_quote_extractions q ON q.document_id = d.id
    CROSS JOIN LATERAL (SELECT q.document_id IS NOT NULL AND {wiki_quotes.CURRENT} AS current,
                               EXISTS (SELECT 1 FROM doc_chunks c WHERE c.doc_id = d.id) AS has_text,
                               EXISTS (SELECT 1 FROM wiki_quote_requests r WHERE r.document_id = d.id) AS requested) state
    WHERE d.owner_id = :owner AND d.id = ANY(CAST(:ids AS uuid[]))
"""

# Fortschritt nach „Jetzt auswerten“: Stand je Dokument mit Text. „running“ nur,
# solange der Start frisch ist – ein abgestürzter Lauf soll nicht ewig „läuft“ zeigen.
PROGRESS = f"""
    SELECT d.id, coalesce(nullif(d.display_name, ''), d.original_filename) AS title,
           CASE WHEN r.started_at > now() - interval '2 hours' THEN 'running'
                WHEN r.document_id IS NOT NULL THEN 'waiting'
                WHEN q.document_id IS NOT NULL AND {wiki_quotes.CURRENT} THEN q.status
                ELSE 'open' END AS state,
           q.quote_count, q.last_error, q.attempted_at, r.requested_at, r.started_at
    FROM documents d
    LEFT JOIN wiki_quote_extractions q ON q.document_id = d.id
    LEFT JOIN wiki_quote_requests r ON r.document_id = d.id
    WHERE d.owner_id = :owner AND d.id = ANY(CAST(:ids AS uuid[]))
      AND EXISTS (SELECT 1 FROM doc_chunks c WHERE c.doc_id = d.id)
"""
# Dauer je Dokument: Mittel der letzten erfolgreichen Entnahmen (lokales Modell auf dem Pi).
AVERAGE_SECONDS = """
    SELECT avg(duration_seconds) FROM (
        SELECT duration_seconds FROM wiki_quote_extractions
        WHERE owner_id = :owner AND status = 'ok' AND duration_seconds IS NOT NULL
        ORDER BY attempted_at DESC LIMIT 10) recent
"""
# Woran ein angefordertes Dokument wartet, wenn gerade keins aus dem Dossier läuft.
# Im Nachtfenster gehen Sicherung, „Stand der Dinge“ und laufende Entnahmen vor.
WAITING_FOR = """
    SELECT CASE
        WHEN EXISTS (SELECT 1 FROM backup_runs WHERE status = 'running'
                     AND started_at > now() - interval '6 hours') THEN 'maintenance'
        WHEN EXISTS (SELECT 1 FROM background_lanes WHERE key = 'case_summary' AND state = 'running') THEN 'summary'
        WHEN EXISTS (SELECT 1 FROM background_lanes WHERE key = 'wiki_quotes' AND state = 'running') THEN 'other'
    END
"""
# So lange darf die Übernahme einer Anforderung dauern, bevor wir von einer Störung ausgehen.
STALLED_AFTER_SECONDS = 90
STATE_ORDER = {"running": 0, "waiting": 1, "failed": 2, "ok": 2, "open": 3}


def _iso(value):
    return value.isoformat() if value else None


def kind_of(value):
    """Art eines Fakts nach Rangfolge Betrag → Termin → Kennung → Weitere."""
    if AMOUNT.search(value):
        return "amount"
    if DATE.search(value):
        return "date"
    if REFERENCE.search(value):
        return "reference"
    return "other"


# „0,00“ oder „0,00 €“ als Kernwert sagt nichts aus.
ZERO = re.compile(r"^0+(?:[,.]0+)?\s*(?:€|EUR)?$", re.IGNORECASE)


# Briefformeln und Verweise auf das Blatt selbst – nur ohne Betrag, Datum oder Kennung.
PHRASE = re.compile(
    r"\bsehr geehrte|\bherzlichen? (?:glückwunsch|dank)|\bvielen dank\b|\b(?:bedanken|freuen) (?:wir )?uns\b|"
    r"\bmit (?:freundlichen|besten) grüßen|\bauf (?:den|der) (?:folge|rück|nächsten )seiten?\b|"
    r"\bhaben sie (?:noch )?fragen\b|\b(?:gerne?|jederzeit) für sie da\b", re.IGNORECASE)
MONEY = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})*,\d{2}(?!\d)")


def is_noise(value, confidence, kind=None, core=None):
    if confidence is not None and confidence < MIN_CONFIDENCE:
        return True
    if core and ZERO.match(core.strip()):
        return True
    # Ohne Kernwert: ein Zitat, dessen Beträge alle null sind („Nettobetrag Fahrzeuge 0,00“).
    amounts = MONEY.findall(value) if not core else []
    if amounts and all(ZERO.match(amount) for amount in amounts):
        return True
    if len(value.split()) < MIN_WORDS:
        return True
    return (len(value) < MIN_CHARS or bool(PHRASE.search(value))) and (kind or kind_of(value)) == "other"


def normalized(value):
    return " ".join(re.sub(r"[^\w€%]+", " ", value.casefold()).split())


def _sort_key(row):
    day = row["document_date"]
    # Neuere Dokumente zuerst, im Dokument nach Seite und Stelle.
    return (day is None, -(day.toordinal()) if day else 0, str(row["document_id"]),
            row["page_from"] or 0, row["start_offset"] or 0)


def _clean(value):
    return " ".join(str(value or "").split()) or None


def collect(rows):
    """Datenbankzeilen → Fakten: Rauschen weg, Gleiches zusammengeführt.

    Gleich ist dasselbe Zitat oder – mit Bezeichnung aus der KI – dieselbe Bezeichnung
    mit demselben Wert („Jahresbeitrag 419,10 €“ aus drei Stellen ist ein Fakt mit drei Belegen).
    """
    facts = OrderedDict()
    for row in sorted(rows, key=_sort_key):
        quote = _clean(row["text"])
        label, value = _clean(row.get("label")), _clean(row.get("value"))
        if not quote or is_noise(quote, row["confidence"], core=value):
            continue
        source = {"id": str(row["document_id"]), "title": row["title"] or "Ohne Titel",
                  "date": row["document_date"].isoformat() if row["document_date"] else None,
                  "page": row["page_from"], "quotes": []}
        key = f"{row['document_id']}:{row['quote_hash'] or hashlib.sha256(normalized(quote).encode()).hexdigest()}"
        group = f"label:{normalized(label)}|{normalized(value)}" if label and value else f"quote:{normalized(quote)}"
        fact = facts.get(group)
        if fact is None:
            facts[group] = fact = {
                "key": key,
                "text": quote,
                "label": label,
                "value": value,
                # Die Art ergibt sich aus Bezeichnung und Wert, sonst aus dem Zitat.
                "kind": kind_of(f"{label} {value}" if label and value else quote),
                "subject": _clean(row["subject"]),
                "quotes": [],
                # Dasselbe Zitat in mehreren Dokumenten: Ausblenden und Melden wirken auf alle Belege.
                "keys": [],
                "claim_ids": [],
                "sources": [],
                "hidden": False,
            }
        if quote not in fact["quotes"]:
            fact["quotes"].append(quote)
        if key not in fact["keys"]:
            fact["keys"].append(key)
        fact["claim_ids"].append(str(row["id"]))
        known = next((item for item in fact["sources"] if item["id"] == source["id"]), None)
        if known is None:
            fact["sources"].append(source)
            known = source
        # Zitate je Dokument: Die Karteikarte eines Dokuments zeigt nur seine eigenen.
        if quote not in known["quotes"]:
            known["quotes"].append(quote)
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
            return ids, []
        rows = self.db.execute(text(FACTS), {"owner": self.owner, "ids": ids}).mappings().all()
        hidden = {row[0] for row in self.db.execute(text(HIDDEN), {"owner": self.owner, "file": file_row["id"]})}
        facts = collect(rows)
        for fact in facts:
            fact["hidden"] = any(key in hidden for key in fact["keys"])
        return ids, facts

    def _coverage(self, ids):
        row = self.db.execute(text(COVERAGE), {"owner": self.owner, "ids": ids,
                                               "prompt_version": PROMPT_VERSION}).mappings().one() if ids else {}
        evaluated, failed, no_text, requested = (int(row.get(name) or 0)
                                                 for name in ("evaluated", "failed", "no_text", "requested"))
        # requested: wartet nach „Jetzt auswerten“ vorn in der Schlange.
        return {"documents": len(ids), "evaluated": evaluated, "failed": failed, "no_text": no_text,
                "pending": max(len(ids) - evaluated - no_text, 0), "requested": requested,
                "last_error": row.get("last_error")}

    def _progress(self, ids, coverage):
        """Stand der angeforderten Auswertung – nur, solange Dokumente angefordert sind."""
        if not ids or not coverage["requested"]:
            return None
        rows = self.db.execute(text(PROGRESS), {"owner": self.owner, "ids": ids,
                                                "prompt_version": PROMPT_VERSION}).mappings().all()
        rows = sorted(rows, key=lambda row: (
            STATE_ORDER[row["state"]],
            # Wartende in Reihenfolge der Schlange, erledigte die jüngsten zuerst.
            (row["requested_at"].timestamp() if row["state"] == "waiting" else
             -(row["attempted_at"].timestamp()) if row["attempted_at"] else 0),
            row["title"] or ""))
        items = [{"id": str(row["id"]), "title": row["title"], "state": row["state"],
                  "quotes": row["quote_count"] if row["state"] == "ok" else None,
                  "error": row["last_error"] if row["state"] == "failed" else None,
                  "started_at": _iso(row["started_at"]) if row["state"] == "running" else None}
                 for row in rows]
        running = [row for row in rows if row["state"] == "running"]
        waiting = sum(row["state"] == "waiting" for row in rows)
        remaining = len(running) + waiting
        waiting_for = None if running else self._waiting_for(rows)
        average = self._scalar(AVERAGE_SECONDS) if waiting_for != "night" else None
        eta = None
        if average and remaining:
            # Das laufende Dokument ist schon zum Teil durch.
            now = datetime.now(timezone.utc)
            eta = float(average) * waiting + sum(max(float(average) - (now - row["started_at"]).total_seconds(), 0.0)
                                          for row in running)
        return {
            "total": len(items),
            "done": sum(item["state"] in ("ok", "failed") for item in items),
            "remaining": remaining,
            "average_seconds": int(average) if average else None,
            "eta_seconds": None if eta is None else int(eta),
            "waiting_for": waiting_for,
            "items": items,
        }

    def _waiting_for(self, rows):
        """Wartegrund für angeforderte Dokumente ohne laufende Entnahme."""
        settings = SettingsService(self.db, self.owner).get_settings()
        if not background_schedule.in_night_window(background_schedule.local_now(), background_schedule.window_of(settings)):
            return "night"
        reason = self._scalar(WAITING_FOR)
        if reason:
            return reason
        requested = [row["requested_at"] for row in rows if row["state"] == "waiting" and row["requested_at"]]
        if requested and (datetime.now(timezone.utc) - min(requested)).total_seconds() > STALLED_AFTER_SECONDS:
            return "stalled"
        return "starting"

    def _extraction(self):
        """Ob und wann der Lauf „Fakten entnehmen“ arbeitet – für die Leertexte des Reiters."""
        settings = SettingsService(self.db, self.owner).get_settings()
        reason = wiki_quotes.unavailable(settings)
        mode = settings.background.wiki_quotes
        window = background_schedule.window_of(settings)
        local = background_schedule.local_now()
        waits = mode == "night" and not background_schedule.in_night_window(local, window)
        # Wo man es einschaltet: „Wissen“ oder „KI-Anbieter“ (Einstellungsbereiche).
        place = "wiki" if not (settings.wiki.enabled and settings.wiki.llm_claim_extraction) else "local_ai"
        return {"available": reason is None, "reason": reason, "settings": place if reason else None, "schedule": mode,
                "window": background_schedule.window_text(window),
                "next_at": background_schedule.next_night_start(local, window) if waits else None}

    def read(self, file_row):
        ids, facts = self._facts(file_row)
        coverage = self._coverage(ids)
        return {"facts": facts, "coverage": coverage, "progress": self._progress(ids, coverage),
                "extraction": self._extraction()}

    def evaluate(self, file_row):
        """„Jetzt auswerten“: die noch offenen Dokumente des Dossiers vorn in den Lauf
        „Fakten entnehmen“ stellen, auch gescheiterte. Start im Nachtfenster."""
        reason = wiki_quotes.unavailable(SettingsService(self.db, self.owner).get_settings())
        if reason:
            raise HTTPException(400, reason)
        ids = [str(doc) for doc in member_ids(self.db, self.owner, file_row)]
        queued = wiki_quotes.request(self.db, self.owner, ids)
        self.db.commit()
        return {**self.read(file_row), "queued": queued}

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
