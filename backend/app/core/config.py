from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "PaperMind Backend"
    app_version: str = "0.8.0"
    production_mode: bool = Field(default=False)
    api_prefix: str = "/api"
    # Swagger/OpenAPI ist standardmäßig AUS (kein ungeschütztes API-Schema in
    # Produktion). In der Dev-Umgebung per EXPOSE_API_DOCS=true einschalten.
    expose_api_docs: bool = Field(default=False)

    backend_port: int = 8000
    database_url: str = Field(default="")
    # Nicht-privilegierte Rolle für die Web-Requests (Row-Level Security wird
    # erzwungen). Leer = Fallback auf database_url (Superuser → RLS unwirksam).
    app_database_url: str = Field(default="")
    # Rolle für den Worker: NOSUPERUSER + BYPASSRLS (system-weiter Zugriff ohne
    # volle Superuser-Rechte). Leer = Fallback auf database_url (Superuser).
    worker_database_url: str = Field(default="")
    # SQLAlchemy connection pool sizing. Sync endpoints run in a threadpool
    # (~40 threads); the default pool of 5 would queue under load. Each process
    # (backend + worker) gets its own pool, so keep totals < Postgres
    # max_connections (default 100).
    db_pool_size: int = Field(default=10, ge=1, le=50)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60)
    # Serverseitige Zeitlimits je Verbindung (0 = aus). Ohne sie blockiert eine
    # hängende Transaktion mit Zeilensperren andere Requests und Jobs unbegrenzt.
    # Migrationen (eigene Alembic-Engine) und Backup/Restore (Superuser-Engine)
    # bleiben bewusst ohne Limits.
    db_app_statement_timeout_ms: int = Field(default=120_000, ge=0)
    db_app_lock_timeout_ms: int = Field(default=15_000, ge=0)
    db_app_idle_in_transaction_timeout_ms: int = Field(default=600_000, ge=0)
    db_worker_lock_timeout_ms: int = Field(default=60_000, ge=0)
    ai_base_url: str = Field(default="http://ai:11434")
    storage_path: str = Field(default="/data/storage")
    public_web_base_url: str = Field(default="")
    upload_max_bytes: int = Field(default=25 * 1024 * 1024)
    upload_request_max_bytes: int = Field(default=100 * 1024 * 1024, ge=1)
    pdf_processing_timeout_seconds: float = Field(default=30.0, ge=1, le=300)
    pdf_processing_memory_mb: int = Field(default=256, ge=128, le=2048)
    # Tesseract plus the loaded OpenCV/PDFium libraries exceed 256 MB of address
    # space on the Pi's 16K-page kernel; the analysis OCR gets its own budget.
    pdf_ocr_memory_mb: int = Field(default=640, ge=256, le=2048)
    cors_allow_origins: str = Field(default="")
    auto_ocr_on_upload: bool = Field(default=True)
    min_text_chars: int = Field(default=300, ge=1)
    text_check_pages: int = Field(default=2, ge=1)
    worker_poll_interval_seconds: int = Field(default=1)
    worker_ocr_timeout_seconds: int = Field(default=900)
    worker_job_lease_seconds: int = Field(default=120, ge=30, le=3600)
    worker_job_heartbeat_seconds: int = Field(default=30, ge=5, le=300)
    # Gesamtfrist je Job. Danach beendet der Worker ihn selbst (failure_kind=timeout),
    # statt den Lease endlos per Heartbeat zu verlängern. OCR: Grundzeit + Zeit je
    # Seite (Pi-Messwerte ~40–60 s/Seite, großzügig bemessen), gedeckelt.
    worker_ocr_deadline_base_seconds: int = Field(default=600, ge=60)
    worker_ocr_deadline_per_page_seconds: int = Field(default=180, ge=10)
    worker_ocr_deadline_max_seconds: int = Field(default=7200, ge=300)
    worker_job_deadline_seconds: int = Field(default=3600, ge=300)
    # Nach so vielen unterbrochenen Übernahmen (Absturz/Neustart) wird ein Job nicht
    # mehr zurückgestellt, sondern als fehlgeschlagen markiert (failure_kind=retry_limit).
    worker_job_max_attempts: int = Field(default=3, ge=1, le=20)
    # Prozess-Heartbeat für den Docker-Healthcheck des Workers. Der Pfad bleibt
    # containerlokal; die JSON-Datei enthält keine Nutzdaten oder Geheimnisse.
    worker_health_path: str = Field(default="/tmp/papermind-worker-health.json")
    worker_health_interval_seconds: int = Field(default=15, ge=5, le=60)
    worker_health_max_age_seconds: int = Field(default=120, ge=30, le=900)
    # Wächter: schafft der Haupt-Loop so lange keinen Durchlauf, beendet sich der
    # Worker selbst, damit Docker ihn neu startet (unhealthy allein startet nichts neu).
    worker_main_loop_stall_seconds: int = Field(default=1800, ge=60, le=86400)
    # Periodischer OCR-Backfill: schließt regelmäßig Lücken (Dokumente ohne OCR).
    ocr_backfill_interval_seconds: int = Field(default=3600, ge=60)
    ocr_backfill_batch_size: int = Field(default=10, ge=1, le=200)
    ocr_backfill_max_retries: int = Field(default=3, ge=0)
    import_inbox_drop_path: str = Field(default="")
    import_inbox_file_stable_seconds: int = Field(default=3, ge=1, le=120)
    search_query_max_length: int = Field(default=256)
    fts_language: Literal["german", "simple"] = Field(default="german")
    index_auto_on_ready: bool = Field(default=True)
    embed_model: str = Field(default="hash-384-v1")
    embed_dim: int = Field(default=384, ge=8)
    embed_batch_size: int = Field(default=32, ge=1, le=256)
    chunk_size_chars: int = Field(default=1000, ge=200)
    chunk_overlap_chars: int = Field(default=100, ge=0)
    ai_embed_timeout_seconds: float = Field(default=30.0, gt=0.0)
    ai_chat_timeout_seconds: float = Field(default=60.0, gt=0.0)
    # KI-Klassifikation (Ollama) je Dokument: große OCR-Texte brauchen länger als
    # die früheren 60 s. Zu knapp -> Klassifikation timeoutet und Dokument bleibt
    # ohne Typ/Summary (ai_status='error').
    ai_classification_timeout_seconds: float = Field(default=180.0, gt=0.0)
    retrieval_max_top_k: int = Field(default=20, ge=1, le=100)
    # HNSW-Suchbreite: höher = besserer Recall der semantischen Suche, etwas mehr
    # Latenz. Wird pro Query als `SET LOCAL hnsw.ef_search` gesetzt (Default 40).
    hnsw_ef_search: int = Field(default=100, ge=1, le=1000)
    dedupe_candidate_limit: int = Field(default=200, ge=10, le=2000)
    dedupe_text_distance_threshold: int = Field(default=6, ge=0, le=64)
    direct_upload_api_key: str = Field(default="")

    # --- Lokale Sprachausgabe (Piper) ---
    tts_model_path: str = Field(default="/opt/piper-voices/de_DE-thorsten-high.onnx")
    tts_emotional_model_path: str = Field(
        default="/opt/piper-voices/de_DE-thorsten_emotional-medium.onnx"
    )
    tts_english_model_path: str = Field(default="/opt/piper-voices/en_US-ryan-high.onnx")
    tts_max_chars: int = Field(default=6000, ge=100, le=20000)
    tts_kokoro_url: str = "http://tts-kokoro:8000"
    tts_cosyvoice_url: str = "http://tts-cosyvoice:8000"
    tts_external_timeout_seconds: float = Field(default=300.0, ge=5.0, le=900.0)

    # --- System-/Hardware-Status (Raspberry Pi) ---
    # Pfad, unter dem das Host-/sys gemountet ist (für Temperatur/Lüfter/Modell).
    # Fällt auf das container-eigene /sys zurück, wenn nicht vorhanden.
    system_sys_path: str = Field(default="/sys")
    # Pfad zu minimal eingebundenen Host-Identitätsdateien (hostname, os-release).
    # Ein vollständiger Host-Root-Mount ist bewusst nicht erforderlich.
    system_host_etc_path: str = Field(default="")
    # Geteiltes Verzeichnis für Power-Kommandos an den Host-Helfer. Leer = aus.
    host_control_dir: str = Field(default="")

    # --- Authentication ---
    # When enabled, every API route (except the public ones and the
    # machine-to-machine upload endpoints) requires a valid session token.
    auth_enabled: bool = Field(default=True)
    # Secret used to sign access tokens. MUST be set in production; if empty an
    # ephemeral key is generated at startup (tokens become invalid on restart).
    auth_secret_key: str = Field(default="")
    auth_token_ttl_seconds: int = Field(default=3600, ge=300)
    auth_refresh_token_ttl_seconds: int = Field(default=30 * 86400, ge=86400)
    auth_cookie_name: str = Field(default="pm_refresh")
    auth_cookie_secure: bool = Field(default=False)
    auth_cookie_samesite: Literal["lax", "strict", "none"] = Field(default="lax")
    auth_login_rate_limit: int = Field(default=10, ge=1, le=100)
    auth_login_rate_window_seconds: int = Field(default=300, ge=10, le=86400)
    # Only these immediate peers may supply a forwarded client address.
    auth_trusted_proxy_cidrs: str = Field(default="")
    # The one address passkeys (Face ID, Touch ID) are bound to, for example
    # https://papermind.fritz.box. Empty = off. Changing it later invalidates
    # every stored passkey; the password always keeps working.
    passkey_origin: str = Field(default="")
    slow_query_threshold_ms: int = Field(default=500, ge=0, le=60000)
    # Bootstrap admin: created on startup only if the users table is empty.
    initial_admin_username: str = Field(default="admin")
    initial_admin_password: str = Field(default="")

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url

    @property
    def sqlalchemy_app_database_url(self) -> str:
        """Verbindung der nicht-privilegierten Web-Rolle (RLS). Fällt auf die
        Superuser-URL zurück, wenn app_database_url nicht gesetzt ist."""
        url = self.app_database_url or self.database_url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def sqlalchemy_worker_database_url(self) -> str:
        """Verbindung der Worker-Rolle (BYPASSRLS). Fällt auf die Superuser-URL
        zurück, wenn worker_database_url nicht gesetzt ist."""
        url = self.worker_database_url or self.database_url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def cors_origins(self) -> list[str]:
        raw = self.cors_allow_origins.strip()
        if not raw:
            return []
        if raw == "*":
            return ["*"]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def fts_regconfig(self) -> str:
        return f"pg_catalog.{self.fts_language}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
