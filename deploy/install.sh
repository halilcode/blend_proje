#!/usr/bin/env bash
# First installation on an Ubuntu server that already has Docker. Safe to run again.
# It creates its own containers, volume, port and timer, and touches nothing else.
set -euo pipefail
cd "$(dirname "$0")"
stop() { echo; echo "DURDU: $1"; exit 1; }

[ "$(id -u)" = 0 ] || stop "root olarak calistirin."
command -v docker > /dev/null || stop "Docker kurulu degil."
if ! docker compose version > /dev/null 2>&1; then
    echo "Docker Compose indiriliyor..."
    mkdir -p /root/.docker/cli-plugins
    curl --fail --silent --show-error --location --output /root/.docker/cli-plugins/docker-compose \
        "https://github.com/docker/compose/releases/download/v2.40.3/docker-compose-linux-$(uname -m)"
    chmod +x /root/.docker/cli-plugins/docker-compose
fi

if [ ! -f server.env ]; then
    port=8090
    ss -Hltn "sport = :$port" | grep -q . && stop "$port portu dolu."
    address="$(curl --silent --max-time 8 https://api.ipify.org || hostname -I | cut -d' ' -f1)"
    random() { head -c 64 /dev/urandom | sha256sum | cut -c1-"$1"; }
    umask 077
    cat > server.env <<END
SITE_HOST=$address
SITE_PORT=$port
SECRET_KEY=$(random 60)
POSTGRES_PASSWORD=$(random 32)
DEMO_PASSWORD=blend-$(random 8)
END
fi
. ./server.env

echo "Site kuruluyor, birkac dakika surebilir..."
bash run.sh || { docker compose --env-file server.env -f compose.yaml logs --tail 30 web; stop "Site acilamadi. Yukaridaki yaziyi gonderin."; }

cat > /etc/systemd/system/outcomia-update.service <<END
[Unit]
Description=Update Outcomia from the production branch
[Service]
Type=oneshot
ExecStart=/bin/bash $PWD/update.sh
END
cat > /etc/systemd/system/outcomia-update.timer <<END
[Unit]
Description=Check for a new Outcomia version every minute
[Timer]
OnBootSec=1min
OnUnitInactiveSec=1min
[Install]
WantedBy=timers.target
END
systemctl daemon-reload
systemctl enable --now outcomia-update.timer > /dev/null 2>&1

echo
echo "=========================================="
echo " SITE HAZIR:  http://$SITE_HOST:$SITE_PORT"
echo " Demo parolasi:  $DEMO_PASSWORD"
echo "=========================================="
