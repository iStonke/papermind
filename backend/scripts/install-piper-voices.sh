#!/bin/sh
set -eu

revision=5e5cbfd83ff2692b1220d72e3effc4a4a62c6dd7
repository="https://huggingface.co/rhasspy/piper-voices/resolve/${revision}"
cache=/tmp/papermind-piper-voices
destination=/opt/piper-voices
install -d "$cache" "$destination"

verified() {
    printf '%s  %s\n' "$2" "$1" | sha256sum --check --status
}

install_voice_file() {
    remote_path=$1
    expected_hash=$2
    filename=${remote_path##*/}
    cached="$cache/$filename"
    if ! verified "$cached" "$expected_hash"; then
        curl --fail --silent --show-error --location --connect-timeout 15 --max-time 180 \
            --retry 3 --retry-all-errors "$repository/$remote_path" --output "$cached.part"
        verified "$cached.part" "$expected_hash"
        mv "$cached.part" "$cached"
    fi
    install -m 0644 "$cached" "$destination/$filename"
}

while [ "$#" -gt 0 ]; do
    voice=$1
    locale=${voice%%-*}
    language=${locale%%_*}
    quality=${voice##*-}
    speaker=${voice#*-}
    speaker=${speaker%-*}
    model="$language/$locale/$speaker/$quality/$voice.onnx"
    install_voice_file "$model" "$2"
    install_voice_file "$model.json" "$3"
    shift 3
done
