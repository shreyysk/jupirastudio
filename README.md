# Jupira Studio

The Jupira Studio portfolio site: songs, micro dramas, ads, 3D and AI films.

- **Visitors** see the portfolio and can send a booking request. There is no public sign-in.
- **Admins** sign in through a hidden URL with a password **and** a 6-digit authenticator code, then edit works, clients, reviews, process steps, page text and booking requests.

Built with Flask, SQLAlchemy, Alembic (Flask-Migrate) and Jinja. SQLite by default; switch to Postgres by setting `DATABASE_URL`.

## Run it locally

Needs Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env
# Edit .env: set SECRET_KEY (see the comment in the file) and choose your own ADMIN_URL_PREFIX.

flask db upgrade                     # creates the database tables
flask seed                           # optional: loads the sample content from the design
flask create-admin                   # asks for a username + password, shows a QR code
flask run                            # http://127.0.0.1:5000
```

`flask create-admin` prints a QR code. Scan it with an authenticator app (Google Authenticator, 1Password, Authy, Microsoft Authenticator...). If the QR code doesn't show, type in the key it prints instead.

Then open `http://127.0.0.1:5000<ADMIN_URL_PREFIX>/login`. Run `flask admin-url` if you forget the path.

## Admin commands

| Command | What it does |
| --- | --- |
| `flask create-admin` | Add an admin (password + authenticator key). Use `--password-stdin` in scripts. |
| `flask set-password NAME` | Change a password. Also signs that admin out everywhere. |
| `flask reset-2fa NAME` | New authenticator key, e.g. after a lost phone. |
| `flask set-active NAME false` | Turn an admin account off (`true` turns it back on). |
| `flask seed` | Fill empty tables with the sample content from the design. |
| `flask admin-url` | Print the admin login path. |

## What admins can change

- **Works**: the videos in the moving grid. Title, client, category (one of the six dock buttons), length label, and three media slots: a short silent preview loop, the full video and a poster. For each slot you can upload a file, pick one already in Files, paste a link, or remove it. A work without videos shows the animated placeholder, like the design.
- **Order**: drag rows by ⠿ (or use ↑ ↓) in Works, Clients, Reviews and Process. The order saves by itself and the site follows it. Works can be filtered by category and reordered inside that category without moving the others. New items can go at the start or the end.
- **Show / hide**: click "shown" / "hidden" in a list to switch a work, client or review on or off without deleting it.
- **Files**: upload many videos, images and documents at once (drag them in; a progress bar shows big uploads), rename them, see where each one is used, copy its link, replace it with a new version everywhere at once, or delete it.
- **Clients**: names and optional logo in the strip. The number of empty "Your name here" slots is a page-text setting.
- **Reviews** (with optional photo) and **Process steps**.
- **Page text**: every heading, paragraph, list, budget option, contact link and the page title. Write `*words*` to show them in the sand accent colour; a new line becomes a line break.
- **Requests**: everything sent through the booking form, with a status (new, contacted, meeting set, won, closed) and private notes.

## Security

- The admin only exists under `ADMIN_URL_PREFIX`. Nothing on the site links to it, `/admin` returns 404, and admin pages return 404 (not a redirect to sign in) until you are signed in. If the variable is empty or too easy to guess (`/admin`, `/login`...), the admin is turned off.
- Passwords are hashed with argon2id. Sign-in needs the password **and** a TOTP code, and a code can't be used twice.
- Sign-in attempts are rate limited (`LOGIN_RATE_LIMIT`, default 5 a minute and 20 an hour per IP), and so is the booking form (`BOOKING_RATE_LIMIT`).
- Every form, including the booking form, is CSRF protected.
- Admin sessions expire after `ADMIN_SESSION_MINUTES` (default 30) without activity. Cookies are HttpOnly and SameSite=Lax, and Secure in production. Changing the password or "Sign out everywhere" ends all other sessions.
- Security headers on every response: a Content-Security-Policy (no inline scripts), X-Frame-Options, nosniff, Referrer-Policy. Admin pages are also `no-store` and `noindex`.
- Everything admins type is escaped before it is shown on the site.

## Production notes

```bash
APP_ENV=production SECRET_KEY=... ADMIN_URL_PREFIX=... gunicorn wsgi:app
```

- With `APP_ENV=production` the app refuses to start without a real `SECRET_KEY`, and cookies are Secure-only.
- Behind a proxy (Railway, Cloudflare), set `TRUSTED_PROXIES` so client IPs (used for rate limits) are read correctly.
- With more than one worker, point `RATELIMIT_STORAGE_URI` at Redis so the limits are shared.
- Run `flask db upgrade` on each deploy.
- `/healthz` returns `{"ok": true}` for health checks.

### Moving to Postgres

Set `DATABASE_URL=postgresql://...` (a `postgres://` URL also works) and run `flask db upgrade`. To add the driver, run `pip install "psycopg[binary]"`. The models only use types that behave the same on SQLite and Postgres.

## Uploaded files and Cloudflare R2

`STORAGE_BACKEND=local` (the default) keeps uploads in `instance/uploads` and serves them at `/media/...`. That is fine on your computer, but most hosts (Railway included) wipe the disk on each deploy, so use R2 when the site is live:

1. In Cloudflare, create an R2 bucket and turn on public access (its r2.dev address) or connect a custom domain.
2. Create an R2 API token with Object Read & Write on that bucket.
3. Set `STORAGE_BACKEND=r2`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` and `R2_PUBLIC_URL`.

Only these types are accepted, and the type is decided by the server, not the browser: mp4, webm, mov, m4v, jpg, png, webp, gif, avif, pdf, doc, docx, txt, zip. SVG is refused because it can carry scripts. The size limit is `MAX_UPLOAD_MB` (500 by default); public requests are capped at 64 KB. Uploads go through the app server, so if you run behind a proxy with its own body limit, raise it too.

Files are not moved when you switch backends. Upload them again (or copy `instance/uploads` into the bucket with the same paths) after switching.

## Planned next rounds (not built yet)

- **Visitor file uploads** in the booking form. Picked files are only listed by name for now.
- **Theme and UI controls.** `site_settings` has a `setting_group` column, so theme options can live beside the page text without a schema change.
- **Railway deploy.**

## Project layout

```
jupira/
  __init__.py        app factory
  config.py          settings from environment variables
  models.py          database tables
  content.py         editable page text: keys, defaults, sample content
  security.py        argon2, TOTP, security headers
  storage.py         local / Cloudflare R2 file storage
  media.py           uploading, finding and deleting files
  public/            the portfolio page and booking endpoint
  admin/             the hidden dashboard
  templates/         Jinja templates (public/index.html is the design)
  static/            site.css and site.js from the design, admin styles
migrations/          Alembic migrations
tests/               pytest
```

## Tests

```bash
pytest
```
