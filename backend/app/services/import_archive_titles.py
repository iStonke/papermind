"""Suggest a document name from titles already used in the owner's archive."""

import heapq
import re
import uuid
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.schemas.import_staging import (
    ImportArchiveTitleMatch,
    ImportArchiveTitleRequest,
    ImportArchiveTitleResponse,
)
from app.services.related_documents import searchable_title, title_parts, title_similarity

_YEAR = re.compile(r"(?<!\w)(?:19|20)\d{2}(?!\w)")
_MONTH = re.compile(
    r"\b(?:Januar|Februar|März|Maerz|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b",
    re.IGNORECASE,
)


def _render_title(title: str, archive_date: date | None, document_date: date | None) -> tuple[str, bool]:
    # Only a single standalone year can be reused safely. Other numbers may
    # be reference numbers, amounts or a different kind of reporting period.
    year = _YEAR.search(title)
    if _MONTH.search(title) or re.search(r"\d", _YEAR.sub("", title, count=1)):
        return "", False
    if not year:
        return title, False
    if archive_date and archive_date.year != int(year[0]):
        return "", False
    if document_date:
        return title[:year.start()] + str(document_date.year) + title[year.end():], False
    before = title[:year.start()].rstrip(" –-_,.(")
    after = title[year.end():].lstrip(" –-_,.)")
    return " ".join(part for part in (before, after) if part), True


def suggest_archive_title(
    db: Session, owner_id: uuid.UUID, request: ImportArchiveTitleRequest,
) -> ImportArchiveTitleResponse:
    sources = [parts for value in (request.subject, request.title) if (parts := title_parts(value))[1]]
    terms = {term for _, meaningful in sources for term in meaningful}
    if not terms:
        return ImportArchiveTitleResponse()

    title_column = searchable_title()
    query = select(Document.id, Document.display_name, Document.original_filename, Document.document_date).where(
        Document.owner_id == owner_id, Document.is_deleted.is_(False),
        or_(*(title_column.contains(term, autoescape=True)
              for term in sorted(terms, key=lambda term: (-len(term), term))[:12])),
    )

    def ranked():
        for row in db.execute(query).yield_per(250):
            title = (row.display_name or "").strip() or row.original_filename
            name = re.sub(r"\.pdf$", "", title, flags=re.IGNORECASE).strip()
            candidate = title_parts(name)
            score = 0.0
            for source in sources:
                similarity, identical = title_similarity(source, candidate)
                if identical:
                    score = 1.0
                    break
                score = max(score, 0.9 * similarity)
                # A descriptive subject such as "Hauptuntersuchung" can
                # stand alone in one title and appear with a sender in another.
                shared = source[1] & candidate[1]
                if len(shared) == 1 and len(next(iter(shared))) >= 8 and min(len(source[1]), len(candidate[1])) == 1:
                    score = max(score, 0.6)
            if not score:
                continue
            suggested, needs_year = _render_title(name, row.document_date, request.document_date)
            if not suggested or len(suggested) > 200:
                continue
            order = (-score, -(row.document_date or date.min).toordinal(), str(row.id))
            yield order, suggested, needs_year, ImportArchiveTitleMatch(
                id=row.id, title=title, document_date=row.document_date,
            )

    groups = {}
    for entry in heapq.nsmallest(60, ranked(), key=lambda entry: entry[0]):
        groups.setdefault((entry[1].casefold(), entry[2]), []).append(entry)
    if not groups:
        return ImportArchiveTitleResponse()
    best = min(groups.values(), key=lambda group: (group[0][0][0], -len(group), group[0][0]))
    _, title, needs_year, _ = best[0]
    return ImportArchiveTitleResponse(title=title, needs_year=needs_year, matches=[entry[3] for entry in best[:3]])
