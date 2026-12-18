#!/bin/sh
set -eu

source_dir=/opt/papermind-dist
target_dir=/usr/share/nginx/html

upload_limit=${UPLOAD_MAX_BYTES:-104857600}
request_limit=${UPLOAD_REQUEST_MAX_BYTES:-104857600}
for limit in "$upload_limit" "$request_limit"; do
    case "$limit" in
        [1-9]*)
            case "$limit" in *[!0-9]*) exit 1 ;; esac
            ;;
        *) exit 1 ;;
    esac
done
if [ "$request_limit" -gt "$upload_limit" ]; then
    upload_limit=$request_limit
fi
# Match the backend's multipart body limit, including framing overhead.
printf 'client_max_body_size %s;\n' "$((upload_limit + 1048576))" > /tmp/papermind-upload-limit.conf

mkdir -p "${target_dir}/assets"

# Copy the active build before pruning to refresh its file timestamps.
cp -R "${source_dir}/assets/." "${target_dir}/assets/"
find "${target_dir}/assets" -type f -mtime +30 -delete

# HTML und sonstige Root-Dateien werden beim Start durch den aktuellen Build
# ersetzt. Keine fremden Datei-Eigentümer übernehmen: der Prozess läuft ohne Root.
find "${source_dir}" -mindepth 1 -maxdepth 1 ! -name assets -exec cp -R {} "${target_dir}/" \;
