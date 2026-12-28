#!/usr/bin/env bash
# Gives the installed site an https:// address through a Cloudflare tunnel.
set -euo pipefail
cd "$(dirname "$0")"
stop() { echo; echo "DURDU: $1"; exit 1; }
[ -f server.env ] || stop "Once install.sh calistirin."

read -rp "Site adresi (ornek: outcomia.alanadiniz.com): " domain
domain="$(echo "$domain" | tr 'A-Z' 'a-z' | sed -E 's#^ *https?://##; s#[/ ].*$##')"
[[ "$domain" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]] || stop "Adres anlasilmadi: $domain"
read -rp "Cloudflare'in verdigi satiri yapistirin: " line
token="$(echo "$line" | grep -oE 'eyJ[A-Za-z0-9_=-]{40,}' | head -1 || true)"
[ -n "$token" ] || stop "Satirda eyJ ile baslayan anahtar bulunamadi."

umask 077
grep -vE '^(SITE_DOMAIN|SITE_ORIGIN|HTTPS|TUNNEL_TOKEN|COMPOSE_PROFILES)=' server.env > server.env.new
cat >> server.env.new <<END
SITE_DOMAIN=$domain
SITE_ORIGIN=https://$domain
HTTPS=1
TUNNEL_TOKEN=$token
COMPOSE_PROFILES=tunnel
END
mv server.env.new server.env
clear 2> /dev/null || true # the token must not stay on the screen
echo "Baglaniyor..."
bash run.sh > /tmp/outcomia-tunnel.log 2>&1 || { tail -20 /tmp/outcomia-tunnel.log; stop "Site baslatilamadi."; }

for _ in $(seq 24); do
    if curl --silent --max-time 5 "https://$domain/healthz/" | grep -q '"status": "ok"'; then
        echo
        echo "=========================================="
        echo " SITE HAZIR:  https://$domain"
        echo "=========================================="
        exit 0
    fi
    sleep 5
done
docker compose --env-file server.env -f compose.yaml logs --tail 8 tunnel | sed 's/eyJ[A-Za-z0-9_=-]*/***/g'
stop "https://$domain henuz acilmadi. Cloudflare'deki adresi ve 'web:8000' ayarini kontrol edin."
