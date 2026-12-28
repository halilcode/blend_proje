#!/usr/bin/env bash
# Runs every minute. GitHub Actions moves the `production` branch only after every test
# passed; when it moves, this switches the site to it. If the new version does not become
# healthy, the previous one is started again and that commit is not retried.
set -euo pipefail
cd "$(dirname "$0")/.."
exec 9> /var/lock/outcomia-update.lock
flock --nonblock 9 || exit 0
git fetch --quiet origin '+refs/heads/production:refs/remotes/origin/production' 2> /dev/null || exit 0
new="$(git rev-parse origin/production)"
old="$(git rev-parse HEAD)"
if [ "$new" = "$old" ] || [ "$new" = "$(cat deploy/.failed 2> /dev/null || true)" ]; then
    exit 0
fi
echo "Updating $old -> $new"
git checkout --quiet --force --detach "$new"
if bash deploy/run.sh; then
    rm -f deploy/.failed
    docker image prune --force --filter label=com.docker.compose.project=outcomia > /dev/null
    echo "Running $new"
else
    echo "$new" > deploy/.failed
    echo "Version $new failed, going back to $old"
    git checkout --quiet --force --detach "$old"
    bash deploy/run.sh
    exit 1
fi
