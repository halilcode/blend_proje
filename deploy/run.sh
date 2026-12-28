#!/usr/bin/env bash
# Build and start the commit that is checked out now. Used by install.sh and update.sh.
set -euo pipefail
cd "$(dirname "$0")"
APP_VERSION="$(git rev-parse HEAD)"
export APP_VERSION
docker compose --env-file server.env -f compose.yaml up --build --detach --wait --wait-timeout 240
