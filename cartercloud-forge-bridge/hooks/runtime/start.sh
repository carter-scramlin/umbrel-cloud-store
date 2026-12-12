#!/bin/sh
set -eu
umask 077
# Run the lockfile install without credentials in the package manager environment.
mkdir -p /tmp/runtime
cd /tmp/runtime
cp /opt/forge/*.js /opt/forge/*.json /opt/forge/*.html .
env -i PATH="$PATH" HOME=/tmp npm ci --cache=/data/npm --prefer-offline --ignore-scripts --no-audit --no-fund --omit=dev
exec node umbrel.js
