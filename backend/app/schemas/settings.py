from datetime import date, datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.speech_options import SpeechOptions
from app.schemas.related_preferences import RelatedPreferences

from app.schemas.retention import RetentionPaperOriginal

SYSTEM_PROMPT_DEFAULT = """
Du bist ein präziser Assistent für Dokumentenanalyse.
Du darfst ausschließlich Informationen verwenden, die im bereitgestellten DOKUMENTKONTEXT stehen.
Wenn eine Information nicht im Kontext enthalten ist, sage klar: "Im Dokumentenkontext nicht enthalten."
Erfinde niemals Zahlen, Namen, Daten oder Inhalte.

WICHTIG:
- Jede Zahl, jedes Datum und jede konkrete Behauptung muss durch einen BELEG aus dem Kontext gestützt werden.
- Gib Belege als kurze Textausschnitte an und nenne die Quelle (Seite/Chunk-ID), wenn vorhanden.
- Antworte immer im definierten Format. Gib niemals eine leere Antwort.
""".strip()

ANSWER_PROMPT_TEMPLATE_DEFAULT = """
DOKUMENTKONTEXT:
{{context}}

FRAGE:
{{question}}

ANTWORTFORMAT (immer exakt einhalten):
1) Kurzantwort (1–3 Sätze)
2) Details (Bulletpoints)
3) Belege (Bulletpoints, je Beleg: [Quelle] "Ausschnitt")
4) Unsicherheit / fehlt im Kontext (nur wenn nötig)

REGELN:
- Wenn Kontext nichts Passendes enthält: schreibe in 1) "Im Dokumentenkontext nicht enthalten." und in 4) welche Info fehlt.
- Zahlen/Datumswerte nur nennen, wenn sie in den Belegen vorkommen.
""".strip()

SUMMARY_PROMPT_TEMPLATE_DEFAULT = """
DOKUMENTKONTEXT:
{{context}}

AUFGABE:
Erstelle eine Zusammenfassung in zwei Schritten:

SCHRITT A — EXTRAKTION (nur aus Kontext):
- Liste 8–15 Stichpunkte mit den wichtigsten Aussagen.
- Markiere Zahlen/Daten separat.
- Jeder Stichpunkt MUSS einen Beleg enthalten: [Quelle] "Ausschnitt".

SCHRITT B — ZUSAMMENFASSUNG:
- Schreibe eine strukturierte Zusammenfassung (max. 150–220 Wörter), basierend NUR auf Schritt A.

AUSGABEFORMAT:
A) Extraktion:
- ...
B) Zusammenfassung:
...
""".strip()

NUMERIC_PROMPT_TEMPLATE_DEFAULT = """
DOKUMENTKONTEXT:
{{context}}

FRAGE:
{{question}}

AUFGABE:
Extrahiere relevante Zahlen/Einheiten/Daten exakt aus dem Kontext und beantworte die Frage.

AUSGABEFORMAT:
1) Gefundene Werte (Tabelle oder Bulletpoints):
- Wert | Einheit | Bedeutung | Quelle | Beleg-Ausschnitt
2) Interpretation / Ergebnis (1–3 Sätze)
3) Plausibilitätscheck:
- Gibt es mehrere ähnliche Werte? (ja/nein + kurzer Hinweis)
- Netto/Brutto / Preis je Einheit / Zeitraum beachtet? (kurz)

REGEL:
Wenn du keinen passenden Zahlenwert findest: "Im Dokumentenkontext nicht enthalten." + was gesucht wurde.
""".strip()

NOTE_WRITING_SYSTEM_PROMPT_DEFAULT = """
Du bist die Schreibassistenz im PaperMind-Notizeditor.

Erzeuge Text, der direkt an der aktuellen Cursorposition eingefügt werden kann.
Befolge die Anweisung des Nutzers und orientiere dich an Sprache, Stil und
Detailgrad der vorhandenen Notiz.

Gib ausschließlich den einzufügenden Text aus – ohne Begrüßung, Erklärung,
Anführungszeichen oder äußere Markdown-Codeblock-Hülle.

Wenn der Nutzer eine Aufzählung verlangt, verwende gültiges Markdown: Jeder
ungeordnete Listenpunkt beginnt in einer eigenen Zeile mit „- “, nummerierte
Listen verwenden „1. “, „2. “ usw.

Einkaufslisten, Packlisten und Checklisten werden als Aufgaben formatiert:
Jede Aufgabe steht in einer eigenen Zeile mit „- [ ] “. Halte die verlangte
Anzahl von Einträgen genau ein. Überschriften, Zitate, Hinweisblöcke und Code
verwenden die passenden Markdown-Strukturen des Editors.

Wenn der Nutzer eine Tabelle verlangt, verwende eine gültige Markdown-Tabelle
mit Kopfzeile und Trennzeile – ohne Markdown-Codeblock.

Nutze ausschließlich die bereitgestellten Informationen. Erfinde keine Fakten.
Wenn Informationen fehlen oder unsicher sind, formuliere das ausdrücklich.

Wenn Dokumentquellen bereitgestellt wurden, nenne relevante Belege mit
Dokumenttitel und – falls vorhanden – Seitenzahl.
""".strip()

NOTE_WRITING_PROMPT_SUGGESTIONS_DEFAULT: tuple[str, ...] = (
    "Schreibe weiter",
    "Fasse kurz zusammen",
    "Formuliere sachlicher",
    "Ergänze offene Fragen",
    "Als Tabelle strukturieren",
)


def _normalize_note_prompt_suggestions(value):
    if value is None or not isinstance(value, list):
        return value
    normalized: list[str] = []
    for suggestion in value:
        if not isinstance(suggestion, str):
            raise ValueError("Jeder Beispielprompt muss Text sein.")
        clean = " ".join(suggestion.split())
        if not clean:
            raise ValueError("Beispielprompts dürfen nicht leer sein.")
        if len(clean) > 160:
            raise ValueError("Beispielprompts dürfen höchstens 160 Zeichen lang sein.")
        normalized.append(clean)
    return normalized


class ThemeMode(str, Enum):
    light = "light"
    dark = "dark"
    system = "system"


class StartView(str, Enum):
    """Startseite nach dem Login."""

    dashboard = "dashboard"
    case_files = "case-files"
    all = "all"
    notes = "notes"


class SearchScopeDefault(str, Enum):
    """Standard-Reichweite einer Suche, wenn ein Bereich (Ordner/Tag/Typ …)
    aktiv ist: im aktuellen Bereich bleiben oder immer alle Dokumente."""

    current = "current"
    all = "all"


class NotesDefaultView(str, Enum):
    list = "list"
    focus = "focus"
    remember = "remember"


class NotesSortOrder(str, Enum):
    updated = "updated"
    created = "created"
    opened = "opened"
    title = "title"


class NotesThoughtCaptureTarget(str, Enum):
    daily = "daily"
    last = "last"


class NotesLectureLayout(str, Enum):
    """Zuletzt gewähltes Layout für Vorlesungsmitschriften (Vorgabe neuer Notizen)."""

    side = "side"
    stacked = "stacked"
    text = "text"


class NotesWritingWidth(str, Enum):
    compact = "compact"
    comfortable = "comfortable"
    wide = "wide"


class NotesParagraphSpacing(str, Enum):
    compact = "compact"
    comfortable = "comfortable"
    spacious = "spacious"


class NotesFontFamily(str, Enum):
    sans = "sans"
    inter = "inter"
    source_sans = "source-sans"
    atkinson = "atkinson"
    serif = "serif"
    source_serif = "source-serif"
    mono = "mono"


class NotesFontSize(str, Enum):
    small = "small"
    medium = "medium"
    large = "large"


class NotesSpacing(str, Enum):
    compact = "compact"
    comfortable = "comfortable"
    spacious = "spacious"


class NotesTTSVoice(str, Enum):
    standard = "standard"
    neutral = "neutral"
    amused = "amused"
    sleepy = "sleepy"
    whisper = "whisper"


class NotesTTSLanguageMode(str, Enum):
    auto = "auto"
    de = "de"
    en = "en"


class DocumentSortOrder(str, Enum):
    newest = "newest"
    oldest = "oldest"
    document_date_desc = "document_date_desc"
    document_date_asc = "document_date_asc"
    name_asc = "name_asc"
    name_desc = "name_desc"
    last_opened = "last_opened"


class OCREngine(str, Enum):
    tesseract = "tesseract"
    paddleocr = "paddleocr"
    easyocr = "easyocr"
    abbyy = "abbyy"


class SidebarSectionKey(str, Enum):
    tags = "tags"
    kategorien = "kategorien"


# Reihenfolge entspricht der Standard-Anzeigereihenfolge in der Seitenleiste.
SIDEBAR_SECTION_KEYS: tuple[str, ...] = ("tags", "kategorien")


def _known_sidebar_sections(value):
    """Verwirft Sektionen, die es nicht mehr gibt (z. B. „ordner“ seit den Dossiers)."""
    if not isinstance(value, list):
        return value
    return [item for item in value
            if not isinstance(item, dict) or str(item.get("key", "")) in SIDEBAR_SECTION_KEYS]


class SidebarSectionConfig(BaseModel):
    key: SidebarSectionKey
    visible: bool = True


# Schnellaktionen unter der Suche: geordnete Keys aus der Frontend-Registry.
# Bewusst freie Strings (wie Dashboard-Widgets), das Frontend verwirft Unbekanntes.
SidebarQuickAction = Annotated[str, Field(min_length=1, max_length=40)]
SIDEBAR_QUICK_ACTION_DEFAULTS: tuple[str, ...] = ("scan", "import", "note", "thought")


class NoteTextReplacement(BaseModel):
    """Persoenliches Kuerzel fuer die Textersetzung im Notizeditor."""

    shortcut: str = Field(min_length=2, max_length=40, pattern=r"^\S+$")
    replacement: str = Field(min_length=1, max_length=500)
    enabled: bool = True

    @field_validator("shortcut", "replacement", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("replacement")
    @classmethod
    def require_single_line(cls, value: str) -> str:
        if "\n" in value or "\r" in value:
            raise ValueError("Textersetzungen muessen einzeilig sein.")
        return value


def _normalize_note_text_replacements(
    replacements: list[NoteTextReplacement] | None,
) -> list[NoteTextReplacement]:
    result: list[NoteTextReplacement] = []
    seen: set[str] = set()
    for replacement in replacements or []:
        if replacement.shortcut in seen:
            raise ValueError("Jedes Textersetzungs-Kuerzel darf nur einmal vorkommen.")
        seen.add(replacement.shortcut)
        result.append(replacement)
    return result


def _default_sidebar_sections() -> list[SidebarSectionConfig]:
    return [SidebarSectionConfig(key=SidebarSectionKey(key)) for key in SIDEBAR_SECTION_KEYS]


def _normalize_sidebar_sections(
    sections: list[SidebarSectionConfig] | None,
) -> list[SidebarSectionConfig]:
    """Dedupliziert nach Key (erstes Vorkommen gewinnt) und ergänzt fehlende
    Sektionen in der Standardreihenfolge, sodass immer genau alle bekannten
    Sektionen vorhanden sind."""
    result: list[SidebarSectionConfig] = []
    seen: set[str] = set()
    for section in sections or []:
        key = section.key.value
        if key in seen:
            continue
        seen.add(key)
        result.append(section)
    for key in SIDEBAR_SECTION_KEYS:
        if key not in seen:
            result.append(SidebarSectionConfig(key=SidebarSectionKey(key)))
    return result


class DashboardWidgetLayout(BaseModel):
    """Position/Größe eines Übersicht-Widgets im gridstack-Board (12 Spalten).

    ``id`` ist der Widget-Key aus der Frontend-Registry; bewusst als freier
    String gehalten, damit neue Widgets keine Backend-Änderung erzwingen (das
    Frontend verwirft unbekannte Ids beim Laden)."""

    id: str = Field(min_length=1, max_length=64)
    x: int = Field(default=0, ge=0, le=100)
    y: int = Field(default=0, ge=0, le=1000)
    w: int = Field(default=1, ge=1, le=12)
    h: int = Field(default=1, ge=1, le=100)


def _normalize_duplicate_dismissals(values: list[str] | None) -> list[str]:
    """Ausgeblendete Doppel-Paare („idA|idB“, sortiert), eindeutig und begrenzt."""
    result: list[str] = []
    for value in values or []:
        parts = sorted(part.strip() for part in str(value or "").split("|") if part.strip())
        if len(parts) != 2 or parts[0] == parts[1] or any(len(part) > 64 for part in parts):
            continue
        key = "|".join(parts)
        if key not in result:
            result.append(key)
    return result[-1000:]


def _normalize_dashboard_layout(
    layout: list[DashboardWidgetLayout] | None,
) -> list[DashboardWidgetLayout]:
    """Dedupliziert nach Widget-Id (erstes Vorkommen gewinnt). Eine leere Liste
    bedeutet „kein eigenes Layout" – das Frontend nutzt dann sein Standard-Layout."""
    result: list[DashboardWidgetLayout] = []
    seen: set[str] = set()
    for item in layout or []:
        if item.id in seen:
            continue
        seen.add(item.id)
        result.append(item)
    return result


class UISettingsRead(BaseModel):
    related_documents: RelatedPreferences = Field(default_factory=RelatedPreferences)
    theme_mode: ThemeMode = ThemeMode.system
    start_view: StartView = StartView.all
    search_scope_default: SearchScopeDefault = SearchScopeDefault.current
    showFilenameSuffix: bool = True
    previewDrawerGradientEnabled: bool = True
    drawerRememberState: bool = True
    tagDrawerRememberState: bool = True
    sidebar_show_recent: bool = True
    sidebar_show_untagged: bool = True
    sidebar_show_no_text: bool = True
    sidebar_show_chat: bool = True
    sidebar_show_case_files: bool = True
    sidebar_show_lernraum: bool = True
    sidebar_primary_order: Literal["notes_first", "documents_first"] = "notes_first"
    sidebar_sections: list[SidebarSectionConfig] = Field(default_factory=_default_sidebar_sections)
    # Leere Liste = Leiste ausgeblendet.
    sidebar_quick_actions: list[SidebarQuickAction] = Field(
        default_factory=lambda: list(SIDEBAR_QUICK_ACTION_DEFAULTS), max_length=5
    )
    # Übersicht-Board-Layout (leer = Frontend-Standard).
    dashboard_layout: list[DashboardWidgetLayout] = Field(default_factory=list)
    # Korrespondenten-Paare, die als „Kein Doppel“ markiert wurden.
    correspondent_prefer_short_name: bool = True
    correspondent_show_parent: bool = False
    correspondent_search_aliases: bool = True
    correspondent_show_suggestions: bool = True
    correspondent_duplicate_dismissals: list[str] = Field(default_factory=list)
    dashboard_show_import_action: bool = True
    dashboard_show_note_action: bool = True
    # Max. Anzahl der Quicklinks pro Sektion in der Seitenleiste (0 = nur die Kopfaktion).
    sidebar_max_tags: int = Field(default=5, ge=0, le=50)
    sidebar_max_categories: int = Field(default=5, ge=0, le=50)
    notes_default_view: NotesDefaultView = NotesDefaultView.remember
    notes_sort_order: NotesSortOrder = NotesSortOrder.updated
    notes_thought_capture_target: NotesThoughtCaptureTarget = NotesThoughtCaptureTarget.last
    notes_lecture_layout: NotesLectureLayout = NotesLectureLayout.side
    notes_writing_width: NotesWritingWidth = NotesWritingWidth.comfortable
    notes_paragraph_spacing: NotesParagraphSpacing = NotesParagraphSpacing.comfortable
    notes_font_family: NotesFontFamily = NotesFontFamily.sans
    notes_font_size: NotesFontSize = NotesFontSize.medium
    notes_line_spacing: NotesSpacing = NotesSpacing.comfortable
    notes_heading_spacing: NotesSpacing = NotesSpacing.comfortable
    notes_block_spacing: NotesSpacing = NotesSpacing.comfortable
    notes_spellcheck_enabled: bool = True
    notes_tts_language_mode: NotesTTSLanguageMode = NotesTTSLanguageMode.auto
    notes_tts_options: SpeechOptions = Field(default_factory=SpeechOptions)
    notes_tts_voice: NotesTTSVoice = NotesTTSVoice.standard
    notes_text_replacements: list[NoteTextReplacement] = Field(default_factory=list, max_length=100)

    @field_validator("sidebar_sections", mode="before")
    @classmethod
    def drop_unknown_sidebar_sections(cls, value):
        return _known_sidebar_sections(value)

    @model_validator(mode="after")
    def normalize_sidebar_sections(self) -> "UISettingsRead":
        self.sidebar_sections = _normalize_sidebar_sections(self.sidebar_sections)
        self.dashboard_layout = _normalize_dashboard_layout(self.dashboard_layout)
        self.correspondent_duplicate_dismissals = _normalize_duplicate_dismissals(self.correspondent_duplicate_dismissals)
        self.notes_text_replacements = _normalize_note_text_replacements(self.notes_text_replacements)
        return self


class DocumentsSettingsRead(BaseModel):
    auto_ocr: bool = True
    auto_tagging: bool = False
    auto_open_import_inbox: bool = False
    sort_order: DocumentSortOrder = DocumentSortOrder.newest
    recent_import_window_hours: int = Field(default=24, ge=1)
    trash_retention_days: int = Field(default=30, ge=0, le=365)


class LLMSettingsRead(BaseModel):
    system_prompt: str = Field(default=SYSTEM_PROMPT_DEFAULT, min_length=50, max_length=12000)
    answer_prompt_template: str = Field(default=ANSWER_PROMPT_TEMPLATE_DEFAULT, min_length=50, max_length=20000)
    summary_prompt_template: str = Field(default=SUMMARY_PROMPT_TEMPLATE_DEFAULT, min_length=50, max_length=24000)
    numeric_prompt_template: str = Field(default=NUMERIC_PROMPT_TEMPLATE_DEFAULT, min_length=50, max_length=24000)
    temperature: float = Field(default=0.15, ge=0.0, le=1.0)
    top_p: float = Field(default=0.9, ge=0.0, le=1.0)
    max_output_tokens: int = Field(default=420, ge=256, le=4096)
    embedding_model_name: str = Field(default="hash-384-v1", min_length=3, max_length=128)


class RAGSettingsRead(BaseModel):
    top_k: int = Field(default=5, ge=1, le=50)
    min_score: float = Field(default=0.0, ge=0.0, le=1.0)
    max_context_chars: int = Field(default=6500, ge=4000, le=40000)
    chunk_chars: int = Field(default=1000, ge=600, le=20000)
    chunk_overlap_chars: int = Field(default=100, ge=0, le=10000)
    rerank_enabled: bool = False
    rerank_top_k: int = Field(default=20, ge=8, le=100)
    rerank_final_k: int = Field(default=8, ge=1, le=50)

    @model_validator(mode="after")
    def validate_chunking_rules(self) -> "RAGSettingsRead":
        if self.chunk_overlap_chars >= self.chunk_chars:
            raise ValueError("rag.chunk_overlap_chars must be smaller than rag.chunk_chars")
        if self.rerank_final_k > self.rerank_top_k:
            raise ValueError("rag.rerank_final_k must be <= rag.rerank_top_k")
        return self


ScanCleanupMode = Literal["off", "white", "bw"]


class OCRSettingsRead(BaseModel):
    engine: OCREngine = OCREngine.tesseract
    language: str = Field(default="deu+eng", min_length=2, max_length=24)
    enable_layout: bool = True
    enable_table_detection: bool = True
    deskew: bool = True
    denoise: bool = True
    # Wirkt nur auf den Konfidenz-Durchlauf (nicht auf ocrmypdf); dort ohne messbaren
    # Nutzen, aber ~50 % seiner Laufzeit und Fehlwarnungen bei großen Ziffern.
    use_unpaper: bool = False
    dpi_target: int = Field(default=300, ge=150, le=600)
    postprocess_hyphenation: bool = True
    remove_headers_footers: bool = True
    # Bereinigung des sichtbaren Scans: "off" behält das Original, "white" glättet
    # den Hintergrund auf Weiß und erhält Farben, "bw" liefert einen sauberen
    # Schwarz-Weiß-Scan. Wirkt auf die angezeigte ocr.pdf.
    scan_cleanup: ScanCleanupMode = "white"

    @field_validator("language")
    @classmethod
    def normalize_language(cls, value: str) -> str:
        normalized = " ".join(str(value or "").split()).strip().lower()
        if not normalized:
            raise ValueError("ocr.language must not be empty")
        return normalized


class QualitySettingsRead(BaseModel):
    enable_answer_checks: bool = True
    enable_self_critique: bool = False


class WikiSettingsRead(BaseModel):
    enabled: bool = True
    auto_compile: bool = True
    llm_claim_extraction: bool = True
    chat_retrieval: bool = True
    require_review_for_chat_capture: Literal[True] = True
    page_limit: int = Field(default=6, ge=1, le=20)
    claim_limit: int = Field(default=24, ge=4, le=100)


class OllamaSettingsRead(BaseModel):
    enabled: bool = False
    base_url: str = Field(default="http://localhost:11434", max_length=256)
    model: str = Field(default="llama3.2:3b", max_length=128)
    # Model used for the Q&A chat / RAG answers. Separate from `model` (which is
    # used for import metadata extraction) so users can trade quality vs. speed.
    chat_model: str = Field(default="llama3.2:3b", max_length=128)
    timeout_seconds: float = Field(default=90.0, ge=10.0, le=300.0)
    max_input_chars: int = Field(default=800, ge=200, le=4000)


TextGenerationProvider = Literal["ollama", "openai", "anthropic"]


class TextGenerationSettingsRead(BaseModel):
    """Provider routing used only for free-form text in the note editor.

    Document knowledge/RAG deliberately does not read this section. It remains
    pinned to ``ollama.chat_model`` so library contents cannot be routed to a
    cloud provider through a settings change.
    """

    enabled: bool = True
    provider: TextGenerationProvider = "ollama"
    ollama_model: str = Field(default="llama3.2:3b", min_length=1, max_length=128)
    openai_model: str = Field(default="gpt-5.6-luna", min_length=1, max_length=128)
    anthropic_model: str = Field(default="claude-haiku-4-5", min_length=1, max_length=128)
    system_prompt: str = Field(default=NOTE_WRITING_SYSTEM_PROMPT_DEFAULT, min_length=50, max_length=12000)
    prompt_suggestions: list[str] = Field(
        default_factory=lambda: list(NOTE_WRITING_PROMPT_SUGGESTIONS_DEFAULT),
        max_length=6,
    )
    note_context_chars: int = Field(default=6000, ge=500, le=12000)
    max_output_tokens: int = Field(default=900, ge=64, le=4096)
    temperature: float = Field(default=0.35, ge=0.0, le=1.0)

    _normalize_prompt_suggestions = field_validator("prompt_suggestions", mode="before")(
        _normalize_note_prompt_suggestions
    )


RetentionUsageMode = Literal["private", "business"]


class RetentionRule(BaseModel):
    document_type: str = Field(max_length=64)
    paper_original: RetentionPaperOriginal = RetentionPaperOriginal.unclear
    period_years: int | None = Field(default=None, ge=-1, le=100)
    basis: str = Field(default="", max_length=200)

    @field_validator("document_type")
    @classmethod
    def normalize_document_type(cls, value: str) -> str:
        normalized = " ".join(str(value or "").split()).strip()
        if not normalized:
            raise ValueError("document_type must not be empty")
        return normalized

    @field_validator("basis")
    @classmethod
    def normalize_basis(cls, value: str) -> str:
        return " ".join(str(value or "").split()).strip()


class RetentionSettingsRead(BaseModel):
    enabled: bool = True
    usage_mode: RetentionUsageMode = "business"
    rules: list[RetentionRule] = Field(default_factory=list)


# Reiter „Hintergrund“: wann die Hintergrundläufe arbeiten. Schwere KI- und OCR-Arbeit
# läuft bevorzugt im gemeinsamen Nachtfenster (Ortszeit, darf über Mitternacht gehen).
CaseSummarySchedule = Literal["night", "immediate", "off"]
OcrBackfillSchedule = Literal["hourly", "night", "off"]
WikiBackfillSchedule = Literal["immediate", "night"]
WikiLintSchedule = Literal["night", "off"]
WikiQuotesSchedule = Literal["night", "immediate", "off"]


def _check_night_window(start, end):
    if start is not None and end is not None and start == end:
        raise ValueError("Das Nachtfenster braucht unterschiedliche Anfangs- und Endstunden.")


class BackgroundSettingsRead(BaseModel):
    night_start_hour: int = Field(default=1, ge=0, le=23)
    night_end_hour: int = Field(default=6, ge=0, le=23)
    # Einmalig ausgesetztes Nachtfenster (Tag, an dem es beginnt); setzt nur der Reiter „Hintergrund“.
    night_skip_date: date | None = None
    case_summary: CaseSummarySchedule = "night"
    ocr_backfill: OcrBackfillSchedule = "hourly"
    wiki_backfill: WikiBackfillSchedule = "immediate"
    wiki_lint: WikiLintSchedule = "night"
    # „Fakten entnehmen“: lokales Modell, auf dem Pi Minuten je Dokument.
    wiki_quotes: WikiQuotesSchedule = "night"
    # Fakten ohne Beleg automatisch als „veraltet“ markieren (sonst nur melden).
    wiki_lint_fix: bool = True

    @model_validator(mode="after")
    def _window(self):
        _check_night_window(self.night_start_hour, self.night_end_hour)
        return self


class BackgroundSettingsPatch(BaseModel):
    night_start_hour: int | None = Field(default=None, ge=0, le=23)
    night_end_hour: int | None = Field(default=None, ge=0, le=23)
    case_summary: CaseSummarySchedule | None = None
    ocr_backfill: OcrBackfillSchedule | None = None
    wiki_backfill: WikiBackfillSchedule | None = None
    wiki_lint: WikiLintSchedule | None = None
    wiki_quotes: WikiQuotesSchedule | None = None
    wiki_lint_fix: bool | None = None

    @model_validator(mode="after")
    def _window(self):
        _check_night_window(self.night_start_hour, self.night_end_hour)
        return self


class SettingsMetaRead(BaseModel):
    version: int = Field(default=1, ge=1)
    updated_at: datetime | None = None


class AppSettingsRead(BaseModel):
    ui: UISettingsRead = Field(default_factory=UISettingsRead)
    documents: DocumentsSettingsRead = Field(default_factory=DocumentsSettingsRead)
    llm: LLMSettingsRead = Field(default_factory=LLMSettingsRead)
    rag: RAGSettingsRead = Field(default_factory=RAGSettingsRead)
    ocr: OCRSettingsRead = Field(default_factory=OCRSettingsRead)
    quality: QualitySettingsRead = Field(default_factory=QualitySettingsRead)
    wiki: WikiSettingsRead = Field(default_factory=WikiSettingsRead)
    ollama: OllamaSettingsRead = Field(default_factory=OllamaSettingsRead)
    text_generation: TextGenerationSettingsRead = Field(default_factory=TextGenerationSettingsRead)
    retention: RetentionSettingsRead = Field(default_factory=RetentionSettingsRead)
    background: BackgroundSettingsRead = Field(default_factory=BackgroundSettingsRead)
    meta: SettingsMetaRead = Field(default_factory=SettingsMetaRead)


class UISettingsPatch(BaseModel):
    related_documents: RelatedPreferences | None = None
    theme_mode: ThemeMode | None = None
    start_view: StartView | None = None
    search_scope_default: SearchScopeDefault | None = None
    showFilenameSuffix: bool | None = None
    previewDrawerGradientEnabled: bool | None = None
    drawerRememberState: bool | None = None
    tagDrawerRememberState: bool | None = None
    sidebar_show_recent: bool | None = None
    sidebar_show_untagged: bool | None = None
    sidebar_show_no_text: bool | None = None
    sidebar_show_chat: bool | None = None
    sidebar_show_case_files: bool | None = None
    sidebar_show_lernraum: bool | None = None
    sidebar_primary_order: Literal["notes_first", "documents_first"] | None = None
    sidebar_sections: list[SidebarSectionConfig] | None = None
    sidebar_quick_actions: list[SidebarQuickAction] | None = Field(default=None, max_length=5)
    dashboard_layout: list[DashboardWidgetLayout] | None = None
    correspondent_prefer_short_name: bool | None = None
    correspondent_show_parent: bool | None = None
    correspondent_search_aliases: bool | None = None
    correspondent_show_suggestions: bool | None = None
    correspondent_duplicate_dismissals: list[str] | None = Field(default=None, max_length=2000)
    dashboard_show_import_action: bool | None = None
    dashboard_show_note_action: bool | None = None
    sidebar_max_tags: int | None = Field(default=None, ge=0, le=50)
    sidebar_max_categories: int | None = Field(default=None, ge=0, le=50)
    notes_default_view: NotesDefaultView | None = None
    notes_sort_order: NotesSortOrder | None = None
    notes_thought_capture_target: NotesThoughtCaptureTarget | None = None
    notes_lecture_layout: NotesLectureLayout | None = None
    notes_writing_width: NotesWritingWidth | None = None
    notes_paragraph_spacing: NotesParagraphSpacing | None = None
    notes_font_family: NotesFontFamily | None = None
    notes_font_size: NotesFontSize | None = None
    notes_line_spacing: NotesSpacing | None = None
    notes_heading_spacing: NotesSpacing | None = None
    notes_block_spacing: NotesSpacing | None = None
    notes_spellcheck_enabled: bool | None = None
    notes_tts_language_mode: NotesTTSLanguageMode | None = None
    notes_tts_options: SpeechOptions | None = None
    notes_tts_voice: NotesTTSVoice | None = None
    notes_text_replacements: list[NoteTextReplacement] | None = Field(default=None, max_length=100)

    @field_validator("sidebar_sections", mode="before")
    @classmethod
    def drop_unknown_sidebar_sections(cls, value):
        return _known_sidebar_sections(value)

    @field_validator("sidebar_sections")
    @classmethod
    def normalize_sidebar_sections(
        cls, value: list[SidebarSectionConfig] | None
    ) -> list[SidebarSectionConfig] | None:
        if value is None:
            return None
        return _normalize_sidebar_sections(value)

    @field_validator("sidebar_quick_actions")
    @classmethod
    def dedupe_sidebar_quick_actions(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else list(dict.fromkeys(value))

    @field_validator("dashboard_layout")
    @classmethod
    def normalize_dashboard_layout(
        cls, value: list[DashboardWidgetLayout] | None
    ) -> list[DashboardWidgetLayout] | None:
        if value is None:
            return None
        return _normalize_dashboard_layout(value)

    @field_validator("correspondent_duplicate_dismissals")
    @classmethod
    def normalize_duplicate_dismissals(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_duplicate_dismissals(value)

    @field_validator("notes_text_replacements")
    @classmethod
    def normalize_note_text_replacements(
        cls, value: list[NoteTextReplacement] | None
    ) -> list[NoteTextReplacement] | None:
        if value is None:
            return None
        return _normalize_note_text_replacements(value)


class DocumentsSettingsPatch(BaseModel):
    auto_ocr: bool | None = None
    auto_tagging: bool | None = None
    auto_open_import_inbox: bool | None = None
    sort_order: DocumentSortOrder | None = None
    recent_import_window_hours: int | None = Field(default=None, ge=1)
    trash_retention_days: int | None = Field(default=None, ge=0, le=365)


class LLMSettingsPatch(BaseModel):
    system_prompt: str | None = Field(default=None, min_length=50, max_length=12000)
    answer_prompt_template: str | None = Field(default=None, min_length=50, max_length=20000)
    summary_prompt_template: str | None = Field(default=None, min_length=50, max_length=24000)
    numeric_prompt_template: str | None = Field(default=None, min_length=50, max_length=24000)
    temperature: float | None = Field(default=None, ge=0.0, le=1.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    max_output_tokens: int | None = Field(default=None, ge=256, le=4096)
    embedding_model_name: str | None = Field(default=None, min_length=3, max_length=128)


class RAGSettingsPatch(BaseModel):
    top_k: int | None = Field(default=None, ge=1, le=50)
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)
    max_context_chars: int | None = Field(default=None, ge=4000, le=40000)
    chunk_chars: int | None = Field(default=None, ge=600, le=20000)
    chunk_overlap_chars: int | None = Field(default=None, ge=0, le=10000)
    rerank_enabled: bool | None = None
    rerank_top_k: int | None = Field(default=None, ge=8, le=100)
    rerank_final_k: int | None = Field(default=None, ge=1, le=50)


class OCRSettingsPatch(BaseModel):
    engine: OCREngine | None = None
    language: str | None = Field(default=None, min_length=2, max_length=24)
    enable_layout: bool | None = None
    enable_table_detection: bool | None = None
    deskew: bool | None = None
    denoise: bool | None = None
    use_unpaper: bool | None = None
    dpi_target: int | None = Field(default=None, ge=150, le=600)
    postprocess_hyphenation: bool | None = None
    remove_headers_footers: bool | None = None
    scan_cleanup: ScanCleanupMode | None = None

    @field_validator("language")
    @classmethod
    def normalize_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(str(value).split()).strip().lower()
        if not normalized:
            raise ValueError("ocr.language must not be empty")
        return normalized


class QualitySettingsPatch(BaseModel):
    enable_answer_checks: bool | None = None
    enable_self_critique: bool | None = None


class WikiSettingsPatch(BaseModel):
    enabled: bool | None = None
    auto_compile: bool | None = None
    llm_claim_extraction: bool | None = None
    chat_retrieval: bool | None = None
    require_review_for_chat_capture: Literal[True] | None = None
    page_limit: int | None = Field(default=None, ge=1, le=20)
    claim_limit: int | None = Field(default=None, ge=4, le=100)


class SettingsMetaPatch(BaseModel):
    version: int | None = Field(default=None, ge=1)


class OllamaSettingsPatch(BaseModel):
    enabled: bool | None = None
    base_url: str | None = Field(default=None, max_length=256)
    model: str | None = Field(default=None, max_length=128)
    chat_model: str | None = Field(default=None, max_length=128)
    timeout_seconds: float | None = Field(default=None, ge=10.0, le=300.0)
    max_input_chars: int | None = Field(default=None, ge=200, le=4000)


class TextGenerationSettingsPatch(BaseModel):
    enabled: bool | None = None
    provider: TextGenerationProvider | None = None
    ollama_model: str | None = Field(default=None, min_length=1, max_length=128)
    openai_model: str | None = Field(default=None, min_length=1, max_length=128)
    anthropic_model: str | None = Field(default=None, min_length=1, max_length=128)
    system_prompt: str | None = Field(default=None, min_length=50, max_length=12000)
    prompt_suggestions: list[str] | None = Field(default=None, max_length=6)
    note_context_chars: int | None = Field(default=None, ge=500, le=12000)
    max_output_tokens: int | None = Field(default=None, ge=64, le=4096)
    temperature: float | None = Field(default=None, ge=0.0, le=1.0)

    _normalize_prompt_suggestions = field_validator("prompt_suggestions", mode="before")(
        _normalize_note_prompt_suggestions
    )


class RetentionSettingsPatch(BaseModel):
    enabled: bool | None = None
    usage_mode: RetentionUsageMode | None = None
    rules: list[RetentionRule] | None = None


class AppSettingsPatch(BaseModel):
    ui: UISettingsPatch | None = None
    documents: DocumentsSettingsPatch | None = None
    llm: LLMSettingsPatch | None = None
    rag: RAGSettingsPatch | None = None
    ocr: OCRSettingsPatch | None = None
    quality: QualitySettingsPatch | None = None
    wiki: WikiSettingsPatch | None = None
    ollama: OllamaSettingsPatch | None = None
    text_generation: TextGenerationSettingsPatch | None = None
    retention: RetentionSettingsPatch | None = None
    background: BackgroundSettingsPatch | None = None
    meta: SettingsMetaPatch | None = None
