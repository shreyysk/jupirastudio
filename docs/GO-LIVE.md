# Going live: the steps only you can do

Everything in the code is done. What is left needs your accounts, passwords and keys, so only you can do it. It takes about an hour. The plan:

```
Visitors ──> Netlify (the public site, plain files from the site/ folder in GitHub)
                │ booking form, file uploads, stats
                ▼
           Flask server (admin + booking API)  ──>  Postgres database (Neon or your host's)
                                                └─>  Cloudflare R2 bucket (videos, images, files)
```

Run `flask check-config` at any time to see what is still missing.

---

## 1. Database (Postgres)

1. Create a free Postgres database at **neon.tech**, or use the one your Flask host offers (Railway and Render both have one).
2. Copy its connection string. It looks like `postgresql://user:password@host/dbname?sslmode=require`.
3. On your computer, put it in `.env`: `DATABASE_URL=postgresql://...`
4. Create the tables, load the sample content and make your admin:
   ```bash
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   flask db upgrade
   flask seed
   flask create-admin               # scan the QR code with your authenticator app
   ```
5. Later, put the same `DATABASE_URL` on the Flask host (step 4).

No extra driver to install, it is already in `requirements.txt`.

## 2. File storage (Cloudflare R2)

Optional. Without it, files stay on the Flask server's disk (`STORAGE_BACKEND=local`), and that server then needs a persistent disk or volume.

1. Cloudflare dashboard › **R2** › **Create bucket**, name `jupira-media`.
2. In that bucket, open **Settings** › **Public access**. Either connect a custom domain such as `media.jupirastudio.com` (best) or turn on the `r2.dev` address. Copy that address.
3. Optional but recommended: create a second bucket, `jupira-private`, and leave public access **off**. Files that visitors attach to the booking form go there.
4. R2 › **Manage R2 API tokens** › **Create API token**, with permission **Object Read & Write** for those buckets. Copy the **Access Key ID**, the **Secret Access Key**, and your **Account ID**.
5. Settings (in `.env` on your computer, and on the Flask host):
   ```
   STORAGE_BACKEND=s3
   S3_BUCKET=jupira-media
   S3_ENDPOINT_URL=https://<ACCOUNT_ID>.r2.cloudflarestorage.com
   S3_REGION=auto
   S3_ACCESS_KEY_ID=<access key id>
   S3_SECRET_ACCESS_KEY=<secret access key>
   S3_PUBLIC_URL=https://media.jupirastudio.com      # or the https://pub-....r2.dev address
   S3_PRIVATE_BUCKET=jupira-private
   ```
6. Run `flask check-config`. It should say `File storage OK s3 bucket jupira-media`.

## 3. Email alerts for new requests

Optional. Requests always show up in the admin either way.

The easy way, with Gmail: Google Account › Security › turn on 2-Step Verification › **App passwords** › create one. Then:
```
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_SECURITY=starttls
MAIL_USERNAME=you@gmail.com
MAIL_PASSWORD=<the 16-letter app password>
MAIL_FROM=you@gmail.com
MAIL_ALERT_TO=you@gmail.com
```
Any other SMTP service works too (Zoho, Brevo, Postmark...). Then run `flask test-email`, or use **Send a test email** on the admin's account page.

## 4. Flask server (the admin and the booking API)

Any Python host that can deploy from GitHub works, such as **Railway** or **Render**. The repo already has a `Procfile`, `gunicorn.conf.py` and a `Dockerfile`.

1. Create a new service from the GitHub repo `shreyysk/jupirastudio`, branch `main` (after PR 1 is merged).
2. Start command, if the host asks: `flask db upgrade && gunicorn wsgi:app`
3. Add these environment variables on the host:
   ```
   APP_ENV=production
   FLASK_APP=wsgi.py
   SECRET_KEY=<new random string: python -c "import secrets; print(secrets.token_urlsafe(48))">
   ADMIN_URL_PREFIX=<your secret admin path, e.g. /studio-k3j9x2>
   TRUSTED_PROXIES=1
   DATABASE_URL=<from step 1>
   SITE_URL=https://<your Netlify domain>
   PUBLIC_API_URL=https://<this server's own address>
   ```
   Add the `S3_*` settings from step 2 and the `MAIL_*` settings from step 3 as well.
4. Deploy, then open `https://<this server>/healthz`. It should show `{"ok": true}`.
5. Sign in at `https://<this server><ADMIN_URL_PREFIX>/login` and press **Publish**.

Keep `SECRET_KEY` and `ADMIN_URL_PREFIX` out of GitHub. The repo is public.

## 5. Netlify (the public site)

1. In the admin, go to **Backup** › **Download static site (.zip)**.
2. Unzip it into a folder called `site/` at the top of the repo, replacing the old one. Commit and push to GitHub.
3. Netlify › **Add new site** › **Import from Git** › pick `shreyysk/jupirastudio`. Set **Base directory** to `site`, leave the build command empty and the publish directory as is.
4. Netlify › **Domain management**: add your domain, for example `jupirastudio.com`.
5. If the domain changed, update `SITE_URL` on the Flask host so the booking form is accepted from it.

**Every time you change content after that:** edit in the admin › **Publish** › download the static site zip › replace `site/` › push. Netlify updates by itself.

## Already done for you

- Postgres support, and the SQLite fallback for local use.
- R2/S3 storage, switched on by settings only.
- Migrations, sample content, and the admin creation with its QR code.
- Email sending, stats, sitemap and share cards.
- The static export with Netlify headers.
- The production start files.
- 62 automated tests.
