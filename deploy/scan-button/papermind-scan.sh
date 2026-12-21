#!/usr/bin/env bash
# =============================================================================
#  PaperMind – Flachbett-Scan über Hardware-Tasten (Canon LiDE 400)
#
#  Der Scanner hängt per USB am HOST (Pi), nicht im unprivilegierten Container.
#  Dieses Script läuft daher auf dem HOST und wird vom Tasten-Poller
#  ``papermind-scan-watch.sh`` aufgerufen, wenn eine Scan-Taste gedrückt wird.
#
#  Es schreibt das fertige PDF in den bestehenden Drop-Ordner ``scan-inbox``.
#  Ab da übernimmt der ganz normale PaperMind-Weg (identisch zur SMB-Aktion):
#    Worker erkennt stabile PDF -> ImportInboxService -> Import-Inbox -> Badge.
#  Es ist also KEIN Backend-/Frontend-Code nötig – der Scanner ist nur ein
#  weiterer PDF-Produzent für scan-inbox.
#
#  Flachbett hat keinen Einzug -> ein Tastendruck = eine Seite. Mehrseitige
#  Dokumente werden als "Batch" gesammelt und mit einer zweiten Taste (oder per
#  Idle-Timeout) zu einer mehrseitigen PDF abgeschlossen.
#
#  Optionaler Live-Modus (pro Scanner in den Scanner-Einstellungen der App):
#  Statt zu sammeln wird jede Seite SOFORT als eigene 1-Seiten-PDF nach
#  scan-inbox/ gelegt. Das Frontend gruppiert mehrere kurz hintereinander
#  eintreffende Seiten im offenen Importfenster zu einem Dokument - button-2
#  wird dann nicht mehr benötigt. Der Worker spiegelt die Einstellung in
#  ``${SCAN_INBOX_DIR}/.papermind-scanner-config`` (siehe worker/main.py,
#  _sync_scanner_live_mode_config); dieses Script liest nur diese Datei.
#
#  Unterbefehle:
#    page          Eine Seite scannen und an den laufenden Batch anhängen.
#    finish        Laufenden Batch zu einer PDF abschließen -> scan-inbox.
#    finalize-idle Batch nur abschließen, wenn er seit IDLE_SECONDS ruht
#                  (Sicherheitsnetz, von einem systemd-Timer aufgerufen).
#    status        Aktuellen Batch-Stand ausgeben (Debug).
#
#  Konfiguration über Environment:
#    SCAN_INBOX_DIR   Ziel-Drop-Ordner (Default: aus Repo-Pfad abgeleitet)
#    SCAN_DEVICE      SANE-Device (leer = Default-Scanner)
#    SCAN_RESOLUTION  DPI (Default 300)
#    SCAN_MODE        Color | Gray | Lineart (Default Color)
#    SCAN_CALIBRATE   auto | Once | Always | Never (Default Once)
#    SCAN_FORMAT      png | jpeg (Default png; jpeg ist verlustbehaftet)
#    SCAN_LIVE_PREVIEW true | false (Default true)
#    SCAN_WIDTH_MM    Scanbreite in mm (Default 210 = A4)
#    SCAN_HEIGHT_MM   Scanhöhe in mm (Default 297 = A4)
#    IDLE_SECONDS     Ruhezeit für finalize-idle (Default 180)
# =============================================================================

set -euo pipefail

# scan-inbox wird standardmäßig aus dem eigenen Repo-Pfad abgeleitet
# (<repo>/deploy/scan-button/ -> <repo>/scan-inbox), damit der Pfad nicht vom
# Benutzernamen abhängt. Per SCAN_INBOX_DIR override-bar.
_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
_REPO_ROOT="$(cd "${_SCRIPT_DIR}/../.." && pwd)"
SCAN_INBOX_DIR="${SCAN_INBOX_DIR:-${_REPO_ROOT}/scan-inbox}"
CANCEL_FILE="${SCAN_INBOX_DIR}/.papermind-scan-cancel"
# Batch-Ablage als Dot-Verzeichnis IM Drop-Ordner: Der Worker ignoriert
# Dateien/Ordner mit führendem Punkt, sieht also nur die fertige PDF.
BATCH_DIR_OVERRIDE="${BATCH_DIR:-}"
LOCK_FILE="${LOCK_FILE:-${SCAN_INBOX_DIR}/.papermind-scan.lock}"

# Gerät: SCAN_DEVICE wird vom Poller (papermind-scan-watch.sh) exportiert;
# leer = SANE-Default-Scanner.
SCAN_DEVICE="${SCAN_DEVICE:-}"
SCAN_RESOLUTION="${SCAN_RESOLUTION:-300}"
SCAN_MODE="${SCAN_MODE:-Color}"
SCAN_CALIBRATE="${SCAN_CALIBRATE:-Once}"
SCAN_FORMAT="${SCAN_FORMAT:-png}"
SCAN_LIVE_PREVIEW="${SCAN_LIVE_PREVIEW:-true}"
SCAN_WIDTH_MM="${SCAN_WIDTH_MM:-210}"
SCAN_HEIGHT_MM="${SCAN_HEIGHT_MM:-297}"
IDLE_SECONDS="${IDLE_SECONDS:-180}"
# Optionale Backend-Job-ID (vom Poller bei UI-ausgelösten Scans gesetzt). Wird in
# den PDF-Dateinamen eingebettet, damit das Backend den Lauf exakt diesem Job
# zuordnen kann. Leer bei Hardware-Tasten / Idle-Finalisierung.
PAPERMIND_SCAN_JOB_ID="${PAPERMIND_SCAN_JOB_ID:-}"
PAPERMIND_SCANNER_DEVICE_KEY="${PAPERMIND_SCANNER_DEVICE_KEY:-}"
LIVE_PREVIEW_PATH="${SCAN_INBOX_DIR}/.papermind-scanner-live-preview.png"
LIVE_PREVIEW_STATUS_PATH="${SCAN_INBOX_DIR}/.papermind-scanner-live-preview.status"
LIVE_PREVIEW_HELPER="${_SCRIPT_DIR}/papermind-live-preview.py"

_scanner_device_hash() {
  if [[ "$PAPERMIND_SCANNER_DEVICE_KEY" =~ ^sane-([0-9a-fA-F]{24})$ ]]; then
    printf '%s' "${BASH_REMATCH[1],,}"
    return
  fi
  if [[ -n "$SCAN_DEVICE" ]] && command -v sha256sum >/dev/null 2>&1; then
    printf '%s' "$SCAN_DEVICE" | sha256sum | cut -c1-24
  fi
}

SCANNER_DEVICE_HASH="$(_scanner_device_hash)"
BATCH_DIR="${BATCH_DIR_OVERRIDE:-${SCAN_INBOX_DIR}/.papermind-batch-${SCANNER_DEVICE_HASH:-default}}"

# Ausgabe sowohl auf stdout (manueller Aufruf) als auch nach syslog – Letzteres,
# damit man bei tastengesteuerten Läufen (scanbd verschluckt stdout) in
# `journalctl -t papermind-scan` sieht, was passiert ist.
log() {
  echo "[papermind-scan] $*"
  command -v logger >/dev/null 2>&1 && logger -t papermind-scan -- "$*" || true
}
die() { log "FEHLER: $*"; exit 1; }

_now_ms() { date +%s%3N; }
_elapsed_ms() {
  local started_ms="$1"
  printf '%s' "$(( $(_now_ms) - started_ms ))"
}

case "$SCAN_CALIBRATE" in
  auto|Once|Always|Never) ;;
  *) die "Ungültiger SCAN_CALIBRATE-Wert: ${SCAN_CALIBRATE}" ;;
esac
case "$SCAN_FORMAT" in
  png) SCAN_EXTENSION="png" ;;
  jpeg) SCAN_EXTENSION="jpg" ;;
  *) die "Ungültiger SCAN_FORMAT-Wert: ${SCAN_FORMAT}" ;;
esac
case "${SCAN_LIVE_PREVIEW,,}" in
  true|false) ;;
  *) die "Ungültiger SCAN_LIVE_PREVIEW-Wert: ${SCAN_LIVE_PREVIEW}" ;;
esac

_require() { command -v "$1" >/dev/null 2>&1 || die "Benötigtes Programm fehlt: $1"; }

# Eingebettete Job-ID für den PDF-Dateinamen: "__pmjob-<uuid>", sonst leer. Der
# Worker löst den Marker wieder heraus (bereinigt den Anzeigenamen) und ordnet
# den Scan exakt diesem Backend-Job zu.
_job_filename_suffix() {
  local id="${PAPERMIND_SCAN_JOB_ID:-}"
  if [[ "$id" =~ ^[0-9a-fA-F-]{36}$ ]]; then
    printf '__pmjob-%s' "$id"
  fi
}

_device_filename_suffix() {
  [[ -n "$SCANNER_DEVICE_HASH" ]] && printf '__pmdev-%s' "$SCANNER_DEVICE_HASH"
}

_write_preview_sidecar() {
  local source_image="$1"
  local target_preview="$2"
  local incoming_preview="${target_preview}.incoming"

  rm -f "$incoming_preview"
  if command -v convert >/dev/null 2>&1; then
    convert "$source_image" -auto-orient -thumbnail '640x640>' -strip "$incoming_preview" 2>/dev/null || {
      rm -f "$incoming_preview"
      return 0
    }
  elif command -v magick >/dev/null 2>&1; then
    magick "$source_image" -auto-orient -thumbnail '640x640>' -strip "$incoming_preview" 2>/dev/null || {
      rm -f "$incoming_preview"
      return 0
    }
  else
    # Kein harter Fehler: die PDF ist der verbindliche Importinhalt. Ohne
    # Preview fällt die App auf das normale PDF.js-Thumbnail zurück.
    return 0
  fi
  [[ -s "$incoming_preview" ]] && mv -f "$incoming_preview" "$target_preview"
}

# Alle device-berührenden Aktionen serialisieren – zwei schnelle Tastendrücke
# dürfen sich nicht überlappen (Scanner erlaubt nur einen Zugriff).
_with_lock() {
  exec 9>"$LOCK_FILE"
  flock 9
}

_scan_args() {
  local output_format="${1:-$SCAN_FORMAT}"
  # Gemeinsame scanimage-Argumente. --device nur setzen, wenn vorgegeben.
  # Die LiDE-400-Scanfläche ist 216 mm breit. Ohne explizite Geometrie nimmt
  # SANE daher rechts 6 mm Scannerbett neben einer A4-Seite mit auf. Das ist
  # die Ursache des dunklen Randkeils bereits im unveränderten Original.
  local -a args=()
  [[ -n "$SCAN_DEVICE" ]] && args+=(--device-name "$SCAN_DEVICE")
  args+=(
    --resolution "$SCAN_RESOLUTION"
    --mode "$SCAN_MODE"
    --calibrate "$SCAN_CALIBRATE"
    -x "$SCAN_WIDTH_MM"
    -y "$SCAN_HEIGHT_MM"
    --format="$output_format"
  )
  printf '%s\n' "${args[@]}"
}

_live_preview_enabled() {
  [[ "${SCAN_LIVE_PREVIEW,,}" == "true" ]] &&
    [[ -f "$LIVE_PREVIEW_HELPER" ]] &&
    command -v python3 >/dev/null 2>&1 &&
    { command -v convert >/dev/null 2>&1 || command -v magick >/dev/null 2>&1; }
}

_clear_live_preview() {
  rm -f "$LIVE_PREVIEW_PATH" "$LIVE_PREVIEW_STATUS_PATH" \
    "${LIVE_PREVIEW_PATH}.incoming" "${LIVE_PREVIEW_STATUS_PATH}.incoming"
}

_finish_scan_status() {
  local status=$?
  (( status != 0 )) && _report_scan_result failed
  _clear_live_preview
  _write_scan_status false
}

_convert_pnm_to_scan_format() {
  local source_pnm="$1"
  local target_image="$2"
  local target_spec="${SCAN_FORMAT}:${target_image}"
  local -a format_args=()
  [[ "$SCAN_FORMAT" == "jpeg" ]] && format_args=(-quality 75)
  if command -v convert >/dev/null 2>&1; then
    convert "$source_pnm" "${format_args[@]}" "$target_spec"
  else
    magick "$source_pnm" "${format_args[@]}" "$target_spec"
  fi
}

# Vom Worker gespiegelte Einstellung lesen (kein jq nötig, einfaches key=value).
# „Seiten sofort senden" ist pro Scanner: bevorzugt die gerätespezifische Datei
# .papermind-scanner-config-<device_key>; fällt auf die legacy-Globaldatei
# zurück, falls der device_key unbekannt ist oder die Datei (noch) fehlt.
_live_page_mode_enabled() {
  local global_cfg="${SCAN_INBOX_DIR}/.papermind-scanner-config"
  local cfg="$global_cfg"
  if [[ -n "$SCANNER_DEVICE_HASH" ]]; then
    local device_cfg="${SCAN_INBOX_DIR}/.papermind-scanner-config-sane-${SCANNER_DEVICE_HASH}"
    [[ -f "$device_cfg" ]] && cfg="$device_cfg"
  fi
  [[ -f "$cfg" ]] && grep -q '^LIVE_PAGE_MODE=true$' "$cfg" 2>/dev/null
}

# Umgekehrte Richtung zu _live_page_mode_enabled: Status für den Worker
# schreiben, damit das Importfenster anzeigen kann, dass aktuell gescannt
# wird. Der Worker liest diese Datei nur, er schreibt sie nicht.
_write_scan_status() {
  local status_file="${SCAN_INBOX_DIR}/.papermind-scanner-status"
  local device_key=""
  [[ -n "$SCANNER_DEVICE_HASH" ]] && device_key="sane-${SCANNER_DEVICE_HASH}"
  if [[ "$1" == "true" ]]; then
    printf 'SCANNING=true\nSTARTED_AT=%s\nDEVICE_KEY=%s\nDEVICE_URI=%s\n' \
      "$(date +%s)" "$device_key" "$SCAN_DEVICE" > "$status_file" 2>/dev/null || true
  else
    printf 'SCANNING=false\nDEVICE_KEY=%s\nDEVICE_URI=%s\n' \
      "$device_key" "$SCAN_DEVICE" > "$status_file" 2>/dev/null || true
  fi
}

# Startzeit (ms) des laufenden Seitenscans. Ein Abbruchsignal gilt nur für den
# Scan, den es meint: Es nennt dessen Job-ID oder ist während des Laufs
# entstanden. Ein liegengebliebenes Signal (Abbruch ohne laufenden Scan) würde
# sonst jeden folgenden Scan sofort beenden.
SCAN_RUN_STARTED_MS=0
SCAN_RESULT_REPORTED=""

_cancel_requested() {
  [[ -f "$CANCEL_FILE" ]] || return 1
  local line rest target modified_ms
  line="$(head -n1 "$CANCEL_FILE" 2>/dev/null || true)"
  rest="${line#*$'\t'}"
  [[ "$rest" == "$line" ]] && rest=""
  target="${rest%%$'\t'*}"
  target="${target//[[:space:]]/}"
  if [[ -n "$PAPERMIND_SCAN_JOB_ID" && "$target" == "$PAPERMIND_SCAN_JOB_ID" ]]; then
    return 0
  fi
  modified_ms="$(stat -c %.3Y "$CANCEL_FILE" 2>/dev/null | tr -d '.' || true)"
  if [[ "$modified_ms" =~ ^[0-9]+$ ]] && (( modified_ms >= SCAN_RUN_STARTED_MS )); then
    return 0
  fi
  log "Veraltetes Abbruchsignal verworfen."
  rm -f "$CANCEL_FILE"
  return 1
}

# Ergebnis eines UI-Laufs an den Worker melden, damit der Job nicht bis zum
# Timeout auf "wird verarbeitet" stehen bleibt. Erfolg meldet die PDF selbst.
_report_scan_result() {
  local result="$1"
  [[ "$PAPERMIND_SCAN_JOB_ID" =~ ^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$ ]] || return 0
  [[ -n "$SCAN_RESULT_REPORTED" ]] && return 0
  SCAN_RESULT_REPORTED="$result"
  local target="${SCAN_INBOX_DIR}/.papermind-scan-result-${PAPERMIND_SCAN_JOB_ID}"
  { printf '%s\n' "$result" > "${target}.part" && mv -f "${target}.part" "$target"; } 2>/dev/null || true
}

# Ein abgebrochener Lauf ist kein Fehler: Teildateien entfernen, Ergebnis
# melden und regulär enden (der EXIT-Trap setzt den Status zurück).
_end_cancelled_scan() {
  rm -f "$@"
  _report_scan_result cancelled
  log "Scan abgebrochen."
  exit 0
}

_scanimage_cancellable() {
  local output="$1"
  local started_ms first_data_logged=0 output_bytes=0
  local scan_output="$output"
  local scan_format="$SCAN_FORMAT"
  local preview_pid=""
  if _live_preview_enabled; then
    scan_output="${output}.pnm"
    scan_format="pnm"
    _clear_live_preview
  fi
  started_ms="$(_now_ms)"
  # shellcheck disable=SC2046
  scanimage $(_scan_args "$scan_format") > "$scan_output" &
  local scan_pid=$!
  if [[ "$scan_format" == "pnm" ]]; then
    python3 "$LIVE_PREVIEW_HELPER" \
      "$scan_output" "$LIVE_PREVIEW_PATH" "$LIVE_PREVIEW_STATUS_PATH" "$scan_pid" &
    preview_pid=$!
  fi
  while kill -0 "$scan_pid" 2>/dev/null; do
    # PNG/PNM-Header werden ggf. schon vor der eigentlichen Bilduebertragung
    # geschrieben. Erst ab 4 KiB werten wir die Datei als echte Scandaten.
    if [[ "$first_data_logged" == 0 && -f "$scan_output" ]]; then
      output_bytes="$(stat -c %s "$scan_output" 2>/dev/null || printf '0')"
      if (( output_bytes >= 4096 )); then
        log "Zeit bis erste Scandaten: $(_elapsed_ms "$started_ms") ms"
        first_data_logged=1
      fi
    fi
    if _cancel_requested; then
      log "Scan wird auf Benutzerwunsch abgebrochen."
      kill "$scan_pid" 2>/dev/null || true
      wait "$scan_pid" 2>/dev/null || true
      [[ -n "$preview_pid" ]] && wait "$preview_pid" 2>/dev/null || true
      rm -f "$CANCEL_FILE" "$output" "$scan_output"
      _clear_live_preview
      return 130
    fi
    sleep 0.1
  done
  local scan_result=0
  wait "$scan_pid" || scan_result=$?
  [[ -n "$preview_pid" ]] && wait "$preview_pid" 2>/dev/null || true
  if (( scan_result != 0 )); then
    rm -f "$scan_output"
    return "$scan_result"
  fi
  if [[ "$scan_format" == "pnm" ]]; then
    _convert_pnm_to_scan_format "$scan_output" "$output"
    rm -f "$scan_output"
  fi
}

# Live-Modus: eine Seite scannen und SOFORT als eigene 1-Seiten-PDF nach
# scan-inbox legen - kein Batch, kein Warten auf button-2.
_scan_live_page() {
  local tmp_dir="${SCAN_INBOX_DIR}/.papermind-live-tmp"
  mkdir -p "$tmp_dir"

  local ts image_part image incoming target preview_target scan_started_ms phase_started_ms
  ts="$(date +%Y%m%d-%H%M%S-%N)"
  image_part="${tmp_dir}/page-${ts}.${SCAN_EXTENSION}.part"
  image="${tmp_dir}/page-${ts}.${SCAN_EXTENSION}"

  log "Scanne Seite live (${SCAN_RESOLUTION}dpi ${SCAN_MODE}, ${SCAN_FORMAT}, Kalibrierung ${SCAN_CALIBRATE}, ${SCAN_WIDTH_MM}x${SCAN_HEIGHT_MM}mm)…"
  scan_started_ms="$(_now_ms)"
  local scan_rc=0
  _scanimage_cancellable "$image_part" || scan_rc=$?
  (( scan_rc == 130 )) && _end_cancelled_scan "$image_part"
  if (( scan_rc != 0 )); then
    rm -f "$image_part"
    die "scanimage fehlgeschlagen (Device frei? Deckel zu? 'scanimage -L' prüfen)"
  fi
  log "Phase Scanneraufnahme: $(_elapsed_ms "$scan_started_ms") ms"
  [[ -s "$image_part" ]] || { rm -f "$image_part"; die "Leeres Scan-Ergebnis"; }
  mv -f "$image_part" "$image"

  incoming="${SCAN_INBOX_DIR}/.incoming-${ts}.pdf"
  target="${SCAN_INBOX_DIR}/Scan-${ts}$(_job_filename_suffix)$(_device_filename_suffix).pdf"
  preview_target="${target}.preview.png"
  phase_started_ms="$(_now_ms)"
  if command -v img2pdf >/dev/null 2>&1; then
    img2pdf --output "$incoming" "$image"
  elif command -v convert >/dev/null 2>&1; then
    convert "$image" "$incoming"   # ImageMagick-Fallback
  else
    rm -f "$image"
    die "Weder img2pdf noch ImageMagick (convert) installiert"
  fi
  log "Phase PDF-Erzeugung: $(_elapsed_ms "$phase_started_ms") ms"
  phase_started_ms="$(_now_ms)"
  _write_preview_sidecar "$image" "$preview_target"
  log "Phase Vorschau: $(_elapsed_ms "$phase_started_ms") ms"
  mv -f "$incoming" "$target"
  rm -f "$image"
  log "Seite live gesendet: ${target##*/}"
}

cmd_page() {
  _require scanimage
  _with_lock
  # Status für die gesamte Lebensdauer dieses Prozesses verwalten: egal ob
  # Live- oder Batch-Pfad gleich normal zurückkehrt oder scanimage weiter
  # unten per die()/exit 1 abbricht (z.B. USB-Disconnect) - der EXIT-Trap
  # setzt den Status garantiert wieder auf "false".
  trap '_finish_scan_status' EXIT
  SCAN_RUN_STARTED_MS="$(_now_ms)"
  _write_scan_status true

  if _live_page_mode_enabled; then
    _scan_live_page
    return
  fi

  mkdir -p "$BATCH_DIR"

  # Nächsten, nullgepolsterten Seitenindex bestimmen.
  local next
  next="$(find "$BATCH_DIR" -maxdepth 1 \( -name 'page-*.png' -o -name 'page-*.jpg' \) -printf '.' 2>/dev/null | wc -c)"
  next=$((next + 1))
  local idx
  idx="$(printf '%03d' "$next")"

  local part="${BATCH_DIR}/page-${idx}.${SCAN_EXTENSION}.part"
  local final="${BATCH_DIR}/page-${idx}.${SCAN_EXTENSION}"
  local scan_started_ms

  log "Scanne Seite ${idx} (${SCAN_RESOLUTION}dpi ${SCAN_MODE}, ${SCAN_FORMAT}, Kalibrierung ${SCAN_CALIBRATE}, ${SCAN_WIDTH_MM}x${SCAN_HEIGHT_MM}mm)…"
  scan_started_ms="$(_now_ms)"
  local scan_rc=0
  _scanimage_cancellable "$part" || scan_rc=$?
  (( scan_rc == 130 )) && _end_cancelled_scan "$part"
  if (( scan_rc != 0 )); then
    rm -f "$part"
    die "scanimage fehlgeschlagen (Device frei? Deckel zu? 'scanimage -L' prüfen)"
  fi
  log "Phase Scanneraufnahme: $(_elapsed_ms "$scan_started_ms") ms"
  [[ -s "$part" ]] || { rm -f "$part"; die "Leeres Scan-Ergebnis"; }
  mv -f "$part" "$final"
  log "Seite ${idx} gespeichert. Batch enthält jetzt ${next} Seite(n)."
}

_finalize() {
  # Setzt den Lock voraus.
  shopt -s nullglob
  local pages=("$BATCH_DIR"/page-*.png "$BATCH_DIR"/page-*.jpg)
  shopt -u nullglob
  if (( ${#pages[@]} == 0 )); then
    log "Kein offener Batch – nichts abzuschließen."
    return 0
  fi

  local ts incoming target preview_target
  ts="$(date +%Y%m%d-%H%M%S)"
  # Erst als Dot-Tempdatei schreiben, dann atomar umbenennen, damit der Worker
  # niemals eine halbfertige PDF sieht (er wartet zusätzlich auf Datei-Ruhe).
  incoming="${SCAN_INBOX_DIR}/.incoming-${ts}.pdf"
  target="${SCAN_INBOX_DIR}/Scan-${ts}$(_job_filename_suffix)$(_device_filename_suffix).pdf"
  preview_target="${target}.preview.png"

  log "Schließe Batch mit ${#pages[@]} Seite(n) zu ${target##*/} ab…"
  if command -v img2pdf >/dev/null 2>&1; then
    img2pdf --output "$incoming" "${pages[@]}"
  elif command -v convert >/dev/null 2>&1; then
    convert "${pages[@]}" "$incoming"   # ImageMagick-Fallback
  else
    die "Weder img2pdf noch ImageMagick (convert) installiert"
  fi

  _write_preview_sidecar "${pages[0]}" "$preview_target"
  mv -f "$incoming" "$target"
  rm -f "$BATCH_DIR"/page-*.png "$BATCH_DIR"/page-*.jpg
  log "Fertig: ${target} – erscheint gleich im Importscreen."
}

cmd_finish() {
  # PDF-Werkzeug wird in _finalize geprüft (img2pdf bevorzugt, sonst convert).
  _with_lock
  _finalize
}

cmd_finalize_idle() {
  _with_lock
  shopt -s nullglob
  local pages=("$BATCH_DIR"/page-*.png "$BATCH_DIR"/page-*.jpg)
  shopt -u nullglob
  (( ${#pages[@]} == 0 )) && { log "Kein offener Batch."; return 0; }

  # Jüngste Seite ermitteln; nur abschließen, wenn lange genug Ruhe herrscht.
  local newest age now
  newest="$(stat -c %Y "${pages[@]}" | sort -nr | head -n1)"
  now="$(date +%s)"
  age=$((now - newest))
  if (( age < IDLE_SECONDS )); then
    log "Batch noch aktiv (${age}s < ${IDLE_SECONDS}s) – warte."
    return 0
  fi
  log "Batch seit ${age}s ruhig – schließe automatisch ab."
  _finalize
}

cmd_status() {
  shopt -s nullglob
  local pages=("$BATCH_DIR"/page-*.png)
  shopt -u nullglob
  log "Offener Batch: ${#pages[@]} Seite(n) in ${BATCH_DIR}"
}

main() {
  mkdir -p "$SCAN_INBOX_DIR"
  case "${1:-}" in
    page)           cmd_page ;;
    finish)         cmd_finish ;;
    finalize-idle)  cmd_finalize_idle ;;
    status)         cmd_status ;;
    *) die "Unbekannter Unterbefehl '${1:-}'. Erlaubt: page | finish | finalize-idle | status" ;;
  esac
}

main "$@"
