#!/usr/bin/env bash
# Reconstruct the server from the pinned official source plus the release patch.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
version=0.1.0-beta.2
base=3c9c9d331dce33638d64bd024de84fb7119f0a1d
dest=${1:?Pass a new output directory}
test ! -e "$dest" || { echo "Output path already exists" >&2; exit 1; }
git clone --depth=1 --branch 2026.12.22 https://github.com/TheSpaghettiDetective/obico-server.git "$dest"
cd "$dest"
test "$(git rev-parse HEAD)" = "$base"
git apply --check "$here/obico.patch"
git apply --index "$here/obico.patch"
test "$(git write-tree)" = "$(cat "$here/server.tree")"
if [[ ${2:-} == --source-only ]]; then exit 0; fi
for component in web jusprin flashforge; do
  image="ghcr.io/carter-scramlin/obico-$component:$version"
  case "$component" in
    web) path=.; file=Dockerfile.jusprin ;;
    jusprin) path=slicing; file=slicing/Dockerfile ;;
    flashforge) path=flashforge; file=flashforge/Dockerfile ;;
  esac
  docker build --platform linux/amd64 --label "org.opencontainers.image.source=https://github.com/carter-scramlin/umbrel-cloud-store" --label "org.opencontainers.image.version=$version" -t "$image" -f "$file" "$path"
done
docker run --rm --network none --cap-drop ALL --read-only --tmpfs /tmp:mode=1777 "ghcr.io/carter-scramlin/obico-flashforge:$version" node --test
docker run --rm --network none --cap-drop ALL --read-only --tmpfs /tmp:mode=1777 "ghcr.io/carter-scramlin/obico-jusprin:$version" python -m unittest -v test_engine
