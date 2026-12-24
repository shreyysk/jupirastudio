# Jupira Studio

> **New here? Read [docs/START-HERE.md](docs/START-HERE.md).** On Windows, double-click `start.bat` (Mac: `start.command`) to run the site on your computer. No accounts are needed.

The Jupira Studio portfolio site: songs, micro dramas, ads, 3D and AI films.

- **Visitors** see the portfolio and can send a booking request. There is no public sign-in.
- **Admins** sign in through a hidden URL with their username or email and a password, then edit the work, reviews, page text and contact details, and read booking requests. The layout and look are fixed in the code.

Built with Flask, SQLAlchemy, Alembic (Flask-Migrate) and Jinja. SQLite by default; switch to Postgres by setting `DATABASE_URL`.

## Run it locally

Needs Python 3.11 or newer. One command does everything (virtual environment, packages, `.env` with a random secret and hidden admin address, database, sample content, first admin):

```bash
python scripts/setup.py
```

Then start it:

```bash
source .venv/bin/activate            # Windows: .venv\Scripts\activate
flask run                            # http://127.0.0.1:5000
```

Sign in at `http://127.0.0.1:5000<ADMIN_URL_PREFIX>/login`; `flask admin-url` prints the path if you forget it. `flask check-config` lists what is set up and what is still missing for going live.

<details><summary>The same steps by hand</summary>

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                 # set SECRET_KEY and your own ADMIN_URL_PREFIX
flask db upgrade && flask seed && flask create-admin
flask run
```
</details>

**Live site:** [docs/GO-LIVE.md](docs/GO-LIVE.md) says where jupirastudio.in runs, how changes reach it, and how to set it up again.

## Admin commands

| Command | What it does |
| --- | --- |
| `flask create-admin` | Add an admin (username, email, password). Use `--password-stdin` in scripts. |
| `flask set-password NAME` | Change a password. Also signs that admin out everywhere and lifts a sign-in pause. |
| `flask set-email NAME EMAIL` | Set the email an admin signs in with and gets reset codes at. |
| `flask set-active NAME false` | Turn an admin account off (`true` turns it back on). |
| `flask seed` | Fill empty tables with the sample content from the design. |
| `flask sample-content` | Add labelled sample works, case studies, clients and reviews to the draft, to check the design (`--remove` takes them out). |
| `flask admin-url` | Print the admin login path. |
| `flask publish` | Publish the current draft (what the admin's Publish button does). |
| `flask make-image-sizes` | Remake the small WebP copies of every uploaded image. |
| `flask export-static --out site` | Write the published site as plain files for a static host (see below). |
| `flask test-email [TO]` | Send a test email with the MAIL_* settings. |
| `flask check-config` | Show what is set up and what is still missing before going live. |
| `flask prune-stats` | Delete visitor stats older than `ANALYTICS_KEEP_DAYS` (run it from cron). |

## What admins can change

- **Work**: the videos in the moving grid. Title, client, category (one of the six dock buttons), length label, and three media slots: a short silent preview loop, the full video and a cover picture (thumbnail). For each slot you can upload a file, pick one already in Files, paste a link, or remove it. A work without videos shows the animated placeholder, like the design. For the cover you can also pick a frame from the video on the edit page. In the homepage grid the loop plays over the cover; leave the loop empty to show the cover there.
- **Order**: drag rows by ⠿ (or use ↑ ↓) in Work and Reviews. The order saves by itself and the site follows it. Works can be filtered by category and reordered inside that category without moving the others. New items can go at the start or the end.
- **Show / hide**: click "shown" / "hidden" in a list to switch a work or review on or off without deleting it.
- **Files** (a link on the Work page): upload many videos, images and documents at once. Each file is checked before it is sent (type, size, HEVC/ProRes, resolution, bitrate, sound in a loop) with a plain explanation, big photos are made smaller in the browser, and every upload shows progress, time left, cancel and try again. A meter shows how much free storage is used. "How to prepare videos and photos" is a guide with HandBrake presets and ffmpeg commands. You can also rename them, see where each one is used, copy its link, replace it with a new version everywhere at once, or delete it.
- **Reviews**, with an optional photo.
- **Page text**: every heading, paragraph, list and budget option, the process steps, the client names, and the title and description Google shows. A client name that is taken out is hidden, not deleted. Write `*words*` to show them in the sand accent colour; a new line becomes a line break.
- **Contact**: email, WhatsApp, social links, and who gets the new-booking emails.
- **Bookings** (the leads inbox): everything sent through the booking form, with the files the visitor attached. Unread count in the menu, search, filters (unread, follow-up due, status), change status straight from the list, a follow-up date, private notes, one-click reply on WhatsApp or email with a greeting filled in, and a CSV download for spreadsheets. Where the visitor came from (Instagram, Google, a `?ref=` link) is saved with each request.
- **Draft and publish**: every change is a draft. "Preview" shows the draft site (desktop, tablet, phone sizes); "Publish" makes it live. Visitors only ever see the last published version.
- **History** (on your account page): every publish is saved. Look at an old version, publish it again, or copy it back into the draft.
- **Backup** (on your account page): download everything (content, requests, files) as one zip, and restore from one.
- **Case studies**: tick "has a case study" on a work to give it its own page (`/work/<slug>`) with summary, challenge, approach, result, credits and tags. While that work plays in the grid, a "See the full story" link appears. `/work/` lists all of them; `/reels` is a full-screen vertical reel of every work.

## What is fixed in the code

The admin only holds content. These are at the top of `jupira/content.py`, and a merge to `main` puts a change live:

- `HOME_SECTIONS`: which homepage sections show, and their order. The menu follows.
- `FIXED`: the colour mode (dark, light, or a switch for visitors), the "Reels" menu link, empty client places, the share-card picture, whether Google may list the site, and the Google and Bing ownership codes.

They win over anything saved earlier in the database or in an older published version. Animations always play, also on devices set to "reduce motion".

## Security

- The admin only exists under `ADMIN_URL_PREFIX`. Nothing on the site links to it, `/admin` returns 404, and admin pages return 404 (not a redirect to sign in) until you are signed in. If the variable is empty or too easy to guess (`/admin`, `/login`...), the admin is turned off.
- Passwords are hashed with argon2id and need at least 12 characters. Wrong details always get the same answer, so nobody can find out which accounts exist.
- After `LOGIN_MAX_FAILURES` (10) wrong passwords in a row, an account pauses for `LOGIN_LOCK_MINUTES` (15), whichever addresses the tries come from. A password reset lifts the pause.
- "Remember this device" keeps a browser signed in for `REMEMBER_DEVICE_DAYS` (30). The database only holds a hash of the device's token, and the account page lists the devices and can remove them.
- "Forgot password?" emails a 6-digit code. It works once, for 10 minutes, for 5 tries, and only in the browser that asked. An account gets at most 3 codes an hour and 10 a day. Codes are stored as keyed hashes.
- A new or changed account email is confirmed with a code too. On a host without a command line, set `ADMIN_EMAIL` and the only admin gets that address at the next start if they have none.
- Sign-in attempts are rate limited (`LOGIN_RATE_LIMIT`, default 5 a minute and 20 an hour per IP), and so is the booking form (`BOOKING_RATE_LIMIT`).
- Every form, including the booking form, is CSRF protected. The one exception: the static copy of the site (Netlify) can't carry a CSRF token, so the booking form is also accepted from the origins in `SITE_URL` / `BOOKING_ALLOWED_ORIGINS`, and only from them.
- Files visitors attach are checked against the same type list as admin uploads, size limited (`BOOKING_MAX_FILES`, `BOOKING_MAX_FILE_MB`), never served publicly, and always download (never open) in the admin.
- Admin sessions expire after `ADMIN_SESSION_MINUTES` (default 30) without activity. Cookies are HttpOnly and SameSite=Lax, and Secure in production. Changing or resetting the password, or "Sign out everywhere", ends every session and forgets every remembered device.
- Security headers on every response: a Content-Security-Policy (no inline scripts), X-Frame-Options, nosniff, Referrer-Policy. Admin pages are also `no-store` and `noindex`.
- Everything admins type is escaped before it is shown on the site.

## Production notes

```bash
APP_ENV=production SECRET_KEY=... ADMIN_URL_PREFIX=... gunicorn wsgi:app
```

`railway.json` (start command, database updates before each deploy, health check), `Procfile` (Render, Heroku-style hosts), `gunicorn.conf.py` (reads `PORT`, long timeout for big uploads) and a `Dockerfile` (runs `flask db upgrade` then gunicorn) are included.

- With `APP_ENV=production` the app refuses to start without a real `SECRET_KEY`, and cookies are Secure-only.
- Behind a proxy (Railway, Cloudflare), set `TRUSTED_PROXIES` so client IPs (used for rate limits) are read correctly.
- With more than one worker, point `RATELIMIT_STORAGE_URI` at Redis so the limits are shared.
- Run `flask db upgrade` on each deploy.
- `/healthz` returns `{"ok": true}` for health checks.

### Moving to Postgres

Set `DATABASE_URL=postgresql://...` (a `postgres://` URL also works; both use the psycopg 3 driver from requirements.txt) and run `flask db upgrade`. The models only use types that behave the same on SQLite and Postgres.

## Uploaded files

Two places to keep uploads, chosen with `STORAGE_BACKEND`:

- **`local`** (default): files are saved in `instance/uploads` (or `UPLOAD_FOLDER`) and served at `/media/...`. The server needs a persistent disk; back the folder up with the database.
- **`s3`**: any S3-compatible bucket, such as Cloudflare R2, AWS S3, Backblaze B2 or Wasabi. Fill in the `S3_*` settings in `.env`. With `S3_PUBLIC_URL`, visitors load images and videos straight from the bucket's public address, so the app server does no media work. Files visitors attach to the booking form can go to a second, private bucket (`S3_PRIVATE_BUCKET`), and the admin downloads them through one-hour signed links. Image size copies, backups with files, and the Netlify export all work the same with either backend. Files already uploaded are not moved when you switch. Download a backup "with files" first, switch, then restore it.

Only these types are accepted, and the server decides the type, not the browser: mp4, webm, mov, m4v, jpg, png, webp, gif, avif, pdf, doc, docx, txt, zip. SVG is refused because it can carry scripts. Admin uploads are limited by `MAX_UPLOAD_MB` (500 by default) for videos, 20 MB for images and 50 MB for documents.

**Staying free.** R2 has no hard stop at its free 10 GB; it just starts charging. So the admin counts what is in the buckets and refuses uploads at 95% of `STORAGE_LIMIT_GB` (10 by default with `s3`, `0` = no limit). Booking files are accepted up to 100%.

**Light versions of films.** With `s3`, `PUBLIC_API_URL` and `GITHUB_PUBLISH_KEY` set, an admin uploads a full-quality film (up to `MAX_ORIGINAL_MB`, 4000 by default) and the `Optimize video` workflow (`.github/workflows/optimize-video.yml`, `scripts/optimize_video.py`) makes a 1080p H.264 version, an 8-second silent loop and a cover picture. `jupira/optimize.py` then switches the work to them, keeps any loop or cover the admin chose, and deletes the original from the bucket (if the live site still shows it, only the admin can delete it, under Files › Not used). Publish waits while a film on a shown work is being made light. The workflow holds no secrets: it proves itself with GitHub's signed identity token, and the server lets in only this workflow on `main`. Its log is public, so it prints no names or links. It is free on a public repository.

**Direct uploads.** With `s3`, the browser sends videos and documents straight to the bucket through a signed one-hour link, so they don't use the app server's traffic (5 GB a month on Render's free plan). The bucket must allow it once: the admin's upload guide shows the CORS policy to paste. Until then the upload falls back to going through the app. Images always go through the app, which makes their small copies. Allow `GET` as well, so that picking a cover frame from a saved video doesn't pass through the app server either (without it the app streams small pieces).

## Email alerts

Set `MAIL_SERVER`, `MAIL_PORT`, `MAIL_SECURITY`, `MAIL_USERNAME`, `MAIL_PASSWORD` and `MAIL_FROM` (any SMTP provider). Every new booking request is then emailed to the people listed in the admin (Contact), or `MAIL_ALERT_TO`, or the contact email. Mail goes out in the background, so visitors never wait, and a mail failure never loses a request. Use "Send a test email" on the account page (or `flask test-email`) to check the settings. With `MAIL_SERVER` empty, email is off and requests still arrive in the admin.

## Visitor stats

Built in, so there is no Google Analytics and no cookie banner. The counts are kept in the database (`page_views` and `site_events`); the admin has no page for them. Each public page view is counted on the server; video plays and case-study clicks come from a tiny beacon. No cookies and no IP addresses are stored: a visitor is a hash of the IP and browser with a secret that changes every day, so nobody can be followed across days. Bots, link previews and browsers that send Do Not Track / Global Privacy Control are skipped. Switch off with `ANALYTICS=off`; run `flask prune-stats` now and then to drop rows older than `ANALYTICS_KEEP_DAYS`.

## Search engines and sharing

Every page has a canonical link, Open Graph and Twitter share cards, and JSON-LD (the studio and its website on the homepage, each case study as a creative work). Each category page (`/reels/ads` and so on) has its own search title and description, kept in `CATEGORY_SEO` in `jupira/content.py`; a category with no videos stays out of search until it has one. `/sitemap.xml` and `/robots.txt` are generated from the published site and never mention the admin path. Set the site address with `SITE_URL` so share cards and the sitemap use the real domain.

## Hosting the public site on Netlify

The public site can be served as plain files from Netlify, while this Flask app (admin, database, uploads, booking form, stats) runs on any small server. Nothing is deployed by this repo; this is how it fits together:

1. Host the Flask app somewhere with a disk (for SQLite and uploads), e.g. `https://studio-api.example.com`. Set `SITE_URL=https://your-netlify-domain` and `PUBLIC_API_URL=https://studio-api.example.com` there.
2. Edit in the admin and press **Publish**.
3. Export the published site: run `flask export-static --out site` on the server.
4. Commit the `site/` folder and push to GitHub.
5. In Netlify, connect the GitHub repo with **Base directory** `site`, no build command. `site/netlify.toml` sets the publish folder and security headers. Netlify rebuilds on every push.

On the static site the booking form posts to `PUBLIC_API_URL/book` (with CORS for your Netlify domain), visitor files go to the Flask server, and page views and video plays are sent there too, so Bookings in the admin and the visitor counts keep working. Videos and images are copied into `site/media/`; GitHub refuses files over 100 MB, so keep full videos under that or link them from a video host.

**Vercel instead of Netlify:** import the repo, set **Root Directory** to `site`, and leave everything else as it is. `site/vercel.json` carries the same headers and the addresses without `.html`.

## The free setup (Cloudflare + Render + Neon)

How jupirastudio.in is hosted, with nothing to pay:

| Part | Where | Notes |
|---|---|---|
| Public pages (`site/`) | Cloudflare Pages | No build command, output folder `site`. `_headers` carries the security headers. |
| Admin, booking form, stats | Render free web service | `render.yaml` holds the settings. Sleeps after 15 quiet minutes and takes about a minute to wake. |
| Database | Neon free Postgres | |
| Videos, images, visitor files | Cloudflare R2 | |
| Email alerts | Resend (`RESEND_API_KEY`) | Render's free plan blocks the mail ports, so Gmail SMTP does not work there. |

Render's free plan has no command line, so the first admin is made in the browser: with `ADMIN_SETUP=on`, open `<server><ADMIN_URL_PREFIX>/setup` once. The page closes as soon as an admin exists.

### Publishing reaches the public site by itself

`.github/workflows/publish-site.yml` is started by the admin's Publish button through GitHub's API (`GITHUB_PUBLISH_KEY`, a fine-grained key for this repository with only Actions read/write; steps in docs/GO-LIVE.md). A merge to `main` that changes code starts it too; it then waits (`scripts/wait_for_deploy.py`) until the server reports that commit or a newer one. It is also scheduled twice an hour as a backup, which GitHub may start hours late. It is free on a public repository. It asks the admin server for the published version (`/site-feed/version`), and only when that changed downloads the pages (`/site-feed/site.zip`), commits them to `site/` on `main`, and Cloudflare Pages deploys them. To run it by hand: GitHub › Actions › Publish site › Run workflow. The feed carries only published pages, never the draft, and answers 503 when the live database is not connected. If the download is incomplete, `site/` stays as it was. GitHub pauses scheduled workflows after 60 days without any commit; the Actions page then shows a button to turn it on again.

## Project layout

```
jupira/
  __init__.py        app factory
  config.py          settings from environment variables
  models.py          database tables
  content.py         editable page text: keys, defaults, sample content
  security.py        argon2, security headers
  accounts.py        sign-in checks, remembered devices, emailed codes
  storage.py         file storage (local folder)
  media.py           uploading, finding and deleting files
  optimize.py        light versions of uploaded films, made by a GitHub workflow
  site.py            layout, draft/publish snapshots, version history
  mailer.py          email alerts (SMTP)
  analytics.py       cookie-free visitor stats
  guide_files/       HandBrake presets offered in the upload guide
  static_export.py   the static copy of the site for Netlify
  public/            the portfolio page and booking endpoint
  admin/             the hidden dashboard (routes, control = layout/publish/backup, leads = requests/stats)
  templates/         Jinja templates (public/index.html is the design)
  static/            site.css and site.js from the design, admin styles
migrations/          Alembic migrations
tests/               pytest
```

## Tests

```bash
pytest
```
