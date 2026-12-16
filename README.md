# Slider

Slider accepts image uploads at `/` and displays approved pictures at
`/slider/`. Caddy serves `/static/` and `/media/` in every Compose mode and
forwards Django requests to the app container.

## Configure

Copy `.env-example` to `.env`. Set `HOSTNAME` without a scheme or path. Use
`localhost` or `127.0.0.1` for local development and a public DNS name
without a port for production. If your shell exports `HOSTNAME`, unset it
before using Compose so the value in `.env` takes effect. `.env-example` has examples for a few more optional settings

Choose one of the following Compose commands. Use the same file pair for
subsequent commands such as `logs`, `exec`, and `down`.

### Local development

```sh
docker compose -f docker-compose.yml -f compose.dev.yml up --build -d
```

Open `http://localhost:8000` or `http://127.0.0.1:8000`. The port is bound to
loopback. Django reloads Python changes and enables the debug toolbar. After
editing a static asset, run `python manage.py collectstatic --noinput` in the
app container or restart it.

### Production with Caddy certificates

Set `HOSTNAME` to your public DNS name and leave `TRUST_PROXY` unset or set it
to `0`. Point the DNS record at the server and allow inbound TCP ports 80 and
443. Caddy obtains and renews the certificate and redirects HTTP to HTTPS.

```sh
docker compose -f docker-compose.yml -f compose.prod.yml up --build -d
```

### Production behind a reverse proxy

Set `HOSTNAME` to the public DNS name and `TRUST_PROXY=1`. Run the upstream
proxy on the Docker host and send HTTPS traffic to `http://127.0.0.1:8000`,
preserving the public `Host` header. The upstream proxy manages certificates
and redirects public HTTP to HTTPS. Caddy listens on loopback and tells Django
the original request scheme is HTTPS. Keep this backend port private.

```sh
docker compose -f docker-compose.yml -f compose.proxy.yml up --build -d
```

Production runs Gunicorn with Django debug disabled in both modes.

## Data and administration

The app applies migrations, compiles translations, and collects static files
on startup. The existing SQLite database and uploads stay in
`backend/db.sqlite3` and `backend/media/` by default. Static files and Caddy
certificate data live in named volumes. Caddy mounts media read-only and
serves files by URL. The slideshow's visibility flag controls listing pictures
in the gallery.

The app generates a Django signing key in `backend/.slider-secret` on first
startup. Keep this file private and persistent. An existing `SECRET_KEY` in
`.env` takes precedence so upgrades can keep their existing signing key.

To create a superuser, run the following command using your mode's Compose
file in place of `compose.dev.yml` if applicable.

```sh
docker compose -f docker-compose.yml -f compose.dev.yml exec app python manage.py createsuperuser
```

Sign in at `/login/` to moderate pictures or use Django admin at `/djadmin/`.
