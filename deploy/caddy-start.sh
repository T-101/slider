#!/bin/sh
set -eu

if [ "${SLIDER_DEV:-0}" = 1 ]; then
    export SLIDER_ADDRESS="http://:80"
    export SLIDER_SCHEME=http
elif [ "$TRUST_PROXY" = 1 ]; then
    if [ "${SLIDER_PROXY:-0}" != 1 ]; then
        echo "Use compose.proxy.yml with TRUST_PROXY=1." >&2
        exit 1
    fi
    export SLIDER_ADDRESS="http://${SLIDER_HOST%%:*}:80"
    export SLIDER_SCHEME=https
elif [ "$TRUST_PROXY" = 0 ]; then
    if [ "${SLIDER_PROXY:-0}" = 1 ]; then
        echo "Set TRUST_PROXY=1 when using compose.proxy.yml." >&2
        exit 1
    fi
    export SLIDER_ADDRESS="$SLIDER_HOST"
    export SLIDER_SCHEME=https
else
    echo "TRUST_PROXY must be 0 or 1." >&2
    exit 1
fi

exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
