#!/bin/sh
set -eu
umask 077
: "${LAYERDOCK_PASSWORD:?Umbrel app password is missing}"
cache=/data/packages
target="$cache/$(uname -m)-$(sha256sum /app/requirements.lock | cut -c1-24)"
if [ ! -d "$target" ]; then
    mkdir -p "$cache"
    stage=$(mktemp -d "$cache/.install-XXXXXXXX")
    trap 'rm -rf "$stage"' EXIT
    (
        unset LAYERDOCK_PASSWORD PANCAKE_TOKEN NTFY_TOKEN
        export TMPDIR="$stage"
        python -m pip install --disable-pip-version-check --no-cache-dir \
            --only-binary=:all: --require-hashes --timeout 90 --no-compile \
            --target "$stage/lib" -r /app/requirements.lock
        PYTHONPATH="$stage/lib" python -c 'import fastapi, http_ece, media, engine, onnxruntime, uvicorn, imageio_ffmpeg, qrcode, access, discover'
    )
    mv "$stage/lib" "$target"
    rmdir "$stage"
    trap - EXIT
fi
export PYTHONPATH="$target"
exec python -m uvicorn server:app --host 0.0.0.0 --port 7920 --no-access-log --no-proxy-headers
