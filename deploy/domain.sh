#!/usr/bin/env bash
# Serves the installed site at a domain name through the nginx of this server.
# It only adds sites-available/outcomia. If nginx rejects it, the file is removed again,
# so the other sites keep running. To move to Cloudflare later, run tunnel.sh.
set -euo pipefail
cd "$(dirname "$0")"
stop() { echo; echo "DURDU: $1"; exit 1; }
[ "$(id -u)" = 0 ] || stop "root olarak calistirin."
[ -f server.env ] || stop "Once install.sh calistirin."
command -v nginx > /dev/null || stop "nginx kurulu degil."
used="$(ss -Hltnp '( sport = :80 or sport = :443 )' | grep -v nginx || true)"
[ -z "$used" ] || stop "80 veya 443 portunu baska bir program kullaniyor: $used"

domain="${1:-}"
[ -n "$domain" ] || read -rp "Site adresi (Keyubu'dan aldiginiz): " domain
domain="$(echo "$domain" | tr 'A-Z' 'a-z' | sed -E 's#^ *https?://##; s#[/ ].*$##')"
[[ "$domain" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]] || stop "Adres anlasilmadi: $domain"
others="$(grep -RlE "server_name[^;]*[[:space:]]${domain//./\\.}[[:space:];]" /etc/nginx/sites-enabled/ 2> /dev/null | grep -v '/outcomia$' || true)"
[ -z "$others" ] || stop "$domain adresini baska bir site kullaniyor: $others"

. ./server.env
site=/etc/nginx/sites-available/outcomia
webroot=/var/www/outcomia
mkdir -p "$webroot"

proxy="    location / {
        proxy_pass http://127.0.0.1:$SITE_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header X-Forwarded-For \$remote_addr;
    }"
challenge="    location /.well-known/acme-challenge/ { root $webroot; }"

activate() { # $1: new content of the site file
    local before=""
    [ -f "$site" ] && before="$(cat "$site")"
    echo "$1" > "$site"
    ln -sfn "$site" /etc/nginx/sites-enabled/outcomia
    if ! nginx -t 2> /tmp/outcomia-nginx.log; then
        if [ -n "$before" ]; then echo "$before" > "$site"; else rm -f "$site" /etc/nginx/sites-enabled/outcomia; fi
        cat /tmp/outcomia-nginx.log
        stop "nginx ayari kabul etmedi, eski haline dondu. Diger siteler etkilenmedi."
    fi
    nginx -s reload
}

settings() { # $1: http or https
    umask 077
    grep -vE '^(SITE_DOMAIN|SITE_ORIGIN|HTTPS|TUNNEL_TOKEN|COMPOSE_PROFILES)=' server.env > server.env.new
    printf 'SITE_DOMAIN=%s\nSITE_ORIGIN=%s://%s\nHTTPS=%s\n' "$domain" "$1" "$domain" "$([ "$1" = https ] && echo 1 || echo 0)" >> server.env.new
    mv server.env.new server.env
    bash run.sh > /tmp/outcomia-domain.log 2>&1 || { tail -20 /tmp/outcomia-domain.log; stop "Site baslatilamadi."; }
}

activate "server {
    listen 80;
    server_name $domain;
    client_max_body_size 10m;
$challenge
$proxy
}"

if ! command -v certbot > /dev/null; then
    echo "certbot kuruluyor..."
    apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq certbot > /dev/null || true
fi
scheme=http
if certbot certonly --webroot -w "$webroot" -d "$domain" --non-interactive --agree-tos \
    --register-unsafely-without-email --keep-until-expiring --deploy-hook "nginx -s reload" > /tmp/outcomia-certbot.log 2>&1; then
    activate "server {
    listen 80;
    server_name $domain;
$challenge
    location / { return 301 https://\$host\$request_uri; }
}
server {
    listen 443 ssl;
    server_name $domain;
    ssl_certificate /etc/letsencrypt/live/$domain/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$domain/privkey.pem;
    client_max_body_size 10m;
$proxy
}"
    scheme=https
else
    grep -iE "detail|error|too many|problem" /tmp/outcomia-certbot.log | head -5 || true
    echo "HTTPS sertifikasi alinamadi, site simdilik http ile acilacak."
fi
echo "Site ayarlaniyor..."
settings "$scheme"
echo
echo "=========================================="
echo " SITE HAZIR:  $scheme://$domain"
echo "=========================================="
