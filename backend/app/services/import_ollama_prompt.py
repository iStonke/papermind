"""Seiteneffektfreie Auswahl und Aufbereitung des OCR-Kontexts für Ollama."""

from __future__ import annotations

import re

from app.services.import_metadata_rules import AMOUNT_RE, DATE_DMY_RE, DATE_YMD_RE

_SIGNAL_KEYWORDS = (
    "rechnung", "rechnungsnummer", "rechnungsnr", "invoice", "gesamtbetrag", "summe", "total", "betrag", "datum",
    "rechnungsdatum", "belegdatum", "kundennummer", "kunden-nr", "vertragsnummer", "aktenzeichen", "frist", "fällig",
    "faellig", "bescheid", "steuer", "versicherung", "kündigung", "kuendigung", "vertrag", "mahnung", "zahlbar",
)


def build_naming_examples_block(examples: list[str] | None, *, max_examples: int = 3, max_len: int = 80) -> str:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in examples or []:
        name = " ".join(str(raw or "").split()).strip()
        if name.lower().endswith(".pdf"):
            name = name[:-4].rstrip()
        if not name:
            continue
        name = name[:max_len].rstrip() if len(name) > max_len else name
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        cleaned.append(name)
        if len(cleaned) >= max_examples:
            break
    if not cleaned:
        return ""
    return (
        "BEISPIELE für bereits vergebene Dateinamen ähnlicher Dokumente. "
        "Orientiere dich für \"subject\" am Schreibmuster/Stil dieser Beispiele, "
        "übernimm sie aber NICHT wörtlich:\n"
        + "\n".join(f"- {name}" for name in cleaned)
        + "\n\n"
    )


def select_staging_llm_text(ocr_text: str, max_chars: int) -> str:
    limit = max(1, int(max_chars or 800))
    lines = [" ".join(line.split()) for line in str(ocr_text or "").splitlines()]
    lines = [line for line in lines if line]
    normalized = "\n".join(lines)
    if len(normalized) <= limit:
        return normalized

    if len(lines) <= 2:
        chunks = []
        for line in lines:
            sentences = re.split(r"(?<=[.!?])\s+|(?<=€)\s+|(?<=EUR)\s+", line, flags=re.IGNORECASE)
            if len(sentences) == 1:
                sentences = [line[start : start + 180].strip() for start in range(0, len(line), 180)]
            chunks.extend(sentences)
        lines = chunks

    scored = []
    for index, line in enumerate(lines):
        lowered = line.lower()
        score = 80 if any(keyword in lowered for keyword in _SIGNAL_KEYWORDS) else 0
        score += 45 if AMOUNT_RE.search(line) else 0
        score += 35 if DATE_DMY_RE.search(line) or DATE_YMD_RE.search(line) else 0
        score += 100 if re.match(r"(?:betreff|thema)\s*:", lowered) else 0
        score += 70 if index + 1 < len(lines) and re.match(r"(?:Sehr geehrt|Guten Tag)", lines[index + 1], re.IGNORECASE) else 0
        if score:
            scored.append((score, index))
    selected = {}
    seen = set()
    remaining = limit
    header_count = min(3, len(lines))
    header_line_limit = min(120, max(20, limit // 8))
    ranked = [
        *range(header_count),
        *(index for _, index in sorted(scored, key=lambda item: (-item[0], item[1])) if index >= header_count),
        *range(header_count, len(lines)),
    ]
    for index in ranked:
        line = lines[index]
        key = line.casefold()
        if key in seen:
            continue
        separator = 1 if selected else 0
        available = remaining - separator
        if available <= 0:
            break
        allocation = min(len(line), header_line_limit if index < header_count else 240, available)
        # A complete short line may be a date, an organization or a heading.
        if allocation < min(20, len(line)):
            continue
        fragment = line[:allocation].rstrip()
        if not any(char.isalnum() for char in fragment):
            continue
        selected[index] = fragment
        seen.add(key)
        remaining -= len(fragment) + separator
    return "\n".join(selected[index] for index in sorted(selected))
