#!/bin/sh
set -eu

if [ "${SLIDER_DEV:-0}" = 1 ]; then
    SLIDER_ADDRESS="http://:80"
    SLIDER_SCHEME=http
else
    case "$TRUST_PROXY" in
        0) SLIDER_ADDRESS="$SLIDER_HOST" ;;
        1) SLIDER_ADDRESS="http://${SLIDER_HOST%%:*}:80" ;;
        *) echo "TRUST_PROXY must be 0 or 1." >&2; exit 1 ;;
    esac
    if [ "$TRUST_PROXY" != "${SLIDER_PROXY:-0}" ]; then
        echo "Use TRUST_PROXY=0 with compose.prod.yml or TRUST_PROXY=1 with compose.proxy.yml." >&2
        exit 1
    fi
    SLIDER_SCHEME=https
fi

export SLIDER_ADDRESS SLIDER_SCHEME
exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
