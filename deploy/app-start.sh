#!/bin/sh
set -eu

if [ -z "${SECRET_KEY:-}" ]; then
    key_file=/app/.slider-secret
    if [ ! -s "$key_file" ]; then
        umask 077
        python -c 'import secrets; print(secrets.token_urlsafe(64))' > "$key_file"
        umask 022
    fi
    export SECRET_KEY="$(cat "$key_file")"
fi

python manage.py compilemessages
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec "$@"
