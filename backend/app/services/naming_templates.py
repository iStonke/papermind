import re
from datetime import date, datetime
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document_type import DocumentType
from app.services.legal_forms import canonicalize_legal_form


_FILENAME_SEPARATOR = " "
_FILENAME_MAX_LEN = 80
_GERMAN_MONTHS = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)
_INVALID_TITLE_CHARS = re.compile(r'[\/\\:*?"<>|]+')
_WHITESPACE_RE = re.compile(r"\s+")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?::([^{}]+))?\}")
_PLACEHOLDER_ALIASES = {
    "typ": "doc_type",
    "dokumenttyp": "doc_type",
    "korrespondent": "correspondent",
    "absender": "issuer",
    "aussteller": "issuer",
    "betreff": "subject",
    "betrag": "amount",
    "datum": "date",
    "jahr": "year",
    "monat": "month",
}
_TRAILING_PUNCT_RE = re.compile(r"[.,;:\-–\s]+$")


FallbackBuilder = Callable[[dict[str, object]], str]


def duplicate_filename_fields(template: str | None) -> list[str]:
    seen = set()
    duplicates = []
    for match in _PLACEHOLDER_RE.finditer(template or ""):
        key = _PLACEHOLDER_ALIASES.get(match[1], match[1])
        if key == "document_type":
            key = "doc_type"
        if key in seen and key not in duplicates:
            duplicates.append(key)
        seen.add(key)
    return duplicates


def _clean_filename_component(value: str, *, max_len: int = 80) -> str:
    text = _INVALID_TITLE_CHARS.sub(" ", str(value or ""))
    text = text.replace("\u00a0", " ")
    text = _WHITESPACE_RE.sub(" ", text).strip(" .-_")
    if len(text) > max_len:
        text = text[:max_len].rstrip(" .-_")
    return text


def _normalize_text(value: str) -> str:
    return _WHITESPACE_RE.sub(" ", str(value or "")).strip()


def _collapse_repeated_tokens(value: str) -> str:
    """Zieht unmittelbar wiederholte Wörter zusammen.

    Verhindert Dopplungen, wenn der Betreff bereits eine Info enthält, die das
    Template erneut anhängt (z. B. "Einkommensteuer 2024 2024" -> "... 2024").
    """
    tokens = str(value or "").split()
    result: list[str] = []
    for token in tokens:
        if result and result[-1].casefold() == token.casefold():
            continue
        result.append(token)
    return " ".join(result)


def _normalize_issuer(value: str) -> str | None:
    text = _normalize_text(value)
    if not text:
        return None
    text = _TRAILING_PUNCT_RE.sub("", text)
    text = canonicalize_legal_form(text)
    text = _clean_filename_component(text, max_len=60)
    return text or None


def _normalize_subject(value: str) -> str | None:
    text = _clean_filename_component(_normalize_text(value), max_len=70)
    return text or None


def _safe_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _format_euro(amount: float) -> str:
    token = f"{amount:.2f}".replace(".", ",")
    return f"{token}€"


def _clip_with_ellipsis(value: str, max_len: int) -> str:
    normalized = _clean_filename_component(value, max_len=max_len + 8)
    if len(normalized) <= max_len:
        return normalized
    if max_len <= 1:
        return normalized[:max_len]
    return f"{normalized[: max_len - 1].rstrip()}…"


def _correspondent_short_name(meta: dict[str, object]) -> str:
    correspondent = meta.get("correspondent")
    short_name = correspondent.get("short_name") if isinstance(correspondent, dict) else meta.get("correspondent_short_name")
    return str(short_name or "").strip()


def build_legacy_filename_from_meta(meta: dict[str, object]) -> str:
    """Fallback ohne Template: Betreff zuerst, kein Dokumenttyp, Leerzeichen-getrennt.

    Der Korrespondent kommt nur dazu, wenn er nicht ohnehin schon im Betreff
    steckt – sonst bleibt er das separat gepflegte Feld.
    """
    subject = _normalize_subject(str(meta.get("subject") or ""))
    raw_issuer = _normalize_issuer(str(meta.get("issuer") or ""))
    issuer = _correspondent_short_name(meta) or raw_issuer
    amount_value = _safe_float(meta.get("amount"))

    parts: list[str] = []
    if subject:
        parts.append(subject)
    if issuer and not any(name and name.casefold() in subject.casefold() for name in (issuer, raw_issuer)):
        parts.append(issuer)
    if not parts:
        parts.append("Dokument")
    if amount_value is not None:
        parts.append(_format_euro(amount_value))

    filename = _clean_filename_component(_FILENAME_SEPARATOR.join(parts), max_len=_FILENAME_MAX_LEN)
    filename = _collapse_repeated_tokens(filename)
    return filename or "Dokument"


class NamingTemplateService:
    """Rendert deterministische Dateinamen aus Dokumenttyp-Templates.

    Fehlende Felder werden bei der Dateinamenerzeugung ausgelassen.
    """

    def __init__(self, db: Session | None = None, *, fallback_builder: FallbackBuilder | None = None) -> None:
        self.db = db
        self.fallback_builder = fallback_builder or build_legacy_filename_from_meta

    def build_filename(self, meta: dict[str, object]) -> str:
        template = self._load_global_template(meta)
        if not template:
            return self.fallback_builder(meta)
        rendered = self.render_template(template, meta)
        filename = _clean_filename_component(rendered, max_len=_FILENAME_MAX_LEN).replace(" - ", _FILENAME_SEPARATOR)
        filename = _collapse_repeated_tokens(filename)
        return filename or self.fallback_builder(meta)

    def _load_global_template(self, meta: dict[str, object]) -> str | None:
        if self.db is None:
            return None
        candidates = [
            _clean_filename_component(str(meta.get("document_type") or ""), max_len=120),
            _clean_filename_component(str(meta.get("doc_type") or ""), max_len=120),
        ]
        for doc_type in dict.fromkeys(candidate for candidate in candidates if candidate):
            template = self.db.execute(
                select(DocumentType.naming_template).where(func.lower(DocumentType.name) == doc_type.lower()).limit(1)
            ).scalar_one_or_none()
            template = str(template or "").strip()
            if template:
                return template
        return None

    def render_template(self, template: str, meta: dict[str, object]) -> str:
        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            fmt = match.group(2)
            value = self._value_for_placeholder(key, meta)
            if value is None or value == "":
                # Fehlende Felder werden weggelassen (kein sichtbares {platzhalter}).
                return ""
            return self._format_value(value, fmt)

        return _PLACEHOLDER_RE.sub(replace, str(template or ""))

    def _value_for_placeholder(self, key: str, meta: dict[str, object]) -> object:
        key = str(key or "").strip()
        canonical = _PLACEHOLDER_ALIASES.get(key, key)
        if canonical == "correspondent":
            correspondent = meta.get("correspondent")
            if isinstance(correspondent, dict):
                return _correspondent_short_name(meta) or correspondent.get("name")
            return _correspondent_short_name(meta) or meta.get("correspondent_name") or meta.get("issuer")
        if canonical == "year":
            parsed = self._parse_date(meta.get("date"))
            return parsed.year if parsed else meta.get("year")
        if canonical == "month":
            # Deutscher Monatsname (z. B. "Dezember"), passend zum Bestandsstil.
            parsed = self._parse_date(meta.get("date"))
            month_num = parsed.month if parsed else None
            if month_num is None:
                try:
                    month_num = int(meta.get("month"))
                except (TypeError, ValueError):
                    month_num = None
            if month_num and 1 <= month_num <= 12:
                return _GERMAN_MONTHS[month_num - 1]
            return None
        if canonical == "amount":
            amount = _safe_float(meta.get("amount"))
            return _format_euro(amount) if amount is not None else meta.get("amount")
        return meta.get(canonical)

    def _format_value(self, value: object, fmt: str | None) -> str:
        fmt = str(fmt or "").strip()
        if fmt == "short":
            return _clip_with_ellipsis(str(value), 40)
        if fmt in {"dd.MM.yyyy", "dd.mm.yyyy"}:
            parsed = self._parse_date(value)
            return parsed.strftime("%d.%m.%Y") if parsed else str(value)
        if fmt == "yyyy":
            parsed = self._parse_date(value)
            return str(parsed.year) if parsed else str(value)
        if fmt == "02d":
            try:
                return f"{int(value):02d}"
            except (TypeError, ValueError):
                return str(value)
        if fmt == "euro":
            amount = _safe_float(value)
            return _format_euro(amount) if amount is not None else str(value)
        return str(value)

    def _parse_date(self, value: object) -> date | None:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        text = str(value or "").strip()
        if not text:
            return None
        for pattern in ("%Y-%m-%d", "%d.%m.%Y"):
            try:
                return datetime.strptime(text, pattern).date()
            except ValueError:
                continue
        return None
