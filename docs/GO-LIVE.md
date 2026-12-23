# Going live, step by step

The code is finished. These steps need your own accounts, so only you can do them. A helper script asks for each value, explains where to find it, tests it, and saves it for you. Plan on about an hour.

```
Visitors ──> Netlify (public site: plain files from the site/ folder on GitHub)
                │ booking form, visitor files, stats
                ▼
           Railway (Flask: hidden admin + booking API) ──> Neon (Postgres database)
                                                       └─> Cloudflare R2 (videos, images, files)
```

**What you need:** a computer with Python 3.11 or newer and git, and accounts on GitHub (you have it), Neon, Cloudflare, Railway and Netlify, plus a Gmail account for the alerts. All have free plans. Cloudflare R2 asks for a card, but 10 GB is free.

---

## Part 0. Get the code on your computer (5 min)

1. Merge PR 1 on GitHub: open the PR › **Merge pull request** › **Confirm**.
2. In a terminal:
   ```bash
   git clone https://github.com/shreyysk/jupirastudio.git
   cd jupirastudio
   python scripts/setup.py
   ```
   This installs everything and makes a **local** test site with its own admin. Scan the QR code it shows. That's for testing on your computer only.

## Part 1–4. Run the guided script (20–30 min)

```bash
python scripts/golive.py
```

Keep this page open next to it. The script asks the questions in this order:

| # | It asks for | Where you get it (click by click) |
|---|---|---|
| 1 | nothing | It makes `SECRET_KEY` and your hidden admin address, e.g. `/studio-k3j9x2a7qp`. **Write the address down.** |
| 2 | Neon **connection string** | [console.neon.tech](https://console.neon.tech) › sign up › **New project** (name `jupira`, region nearest you, e.g. Singapore) › **Create** › on the project page click **Connect** › copy the string that starts with `postgresql://`. The script tests it. |
| 3a | Cloudflare **Account ID** | [dash.cloudflare.com](https://dash.cloudflare.com) › left menu **R2 Object Storage** (the first time, accept the free plan) › the **Account ID** is on the right of the R2 overview page. |
| 3b | bucket names | **Create bucket** › name `jupira-media` › **Create**. Do it again for `jupira-private`. Press Enter to accept these names. |
| 3c | **Access Key ID** and **Secret Access Key** | R2 overview › **Manage API tokens** › **Create Account API token** › name `jupira-site`, permission **Object Read & Write**, **Apply to specific buckets only** › pick both buckets › **Create**. Copy both keys now, they are shown only once. The script tests that it can write to both buckets. |
| 3d | bucket **public address** | Open bucket `jupira-media` › **Settings** › **Public Development URL** › **Enable** (type `allow`) › copy `https://pub-….r2.dev`. Leave `jupira-private` private. You can add your own domain later under **Custom Domains**. |
| 4a | **Gmail address** | The Gmail that will send the alerts. |
| 4b | Gmail **app password** | [myaccount.google.com/security](https://myaccount.google.com/security) › turn on **2-Step Verification** › then [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) › name `Jupira website` › **Create** › copy the 16 letters. The script signs in to Gmail to test it. |
| 4c | who gets the alerts | One or more emails, separated by commas. |
| 5a | public site address | Type `later` the first time (you make the Netlify site in Part 6). |
| 5b | Flask server address | Type `later` the first time (you get it in Part 5). |

Then the script asks: **"Set up the live database now?"** › **Y**. It creates the tables in Neon, loads the sample content, and asks for your **live** admin username and password. Scan the new QR code; it's a different one from the local test admin.

Everything is saved in `.env.production`. It is never committed and holds your passwords, so don't share it.

## Part 5. Put the Flask server on Railway (10 min)

1. [railway.com](https://railway.com) › sign in with GitHub › **New Project** › **Deploy from GitHub repo** › pick `shreyysk/jupirastudio`. Allow access to the repo if asked.
2. Click the new service › **Variables** › **Raw Editor**. Open `.env.production` on your computer, copy everything, paste it in › **Update Variables**. Railway redeploys.
3. **Settings** › **Networking** › **Generate Domain**. Copy the address, e.g. `https://jupirastudio-production.up.railway.app`.
4. Open `https://<that address>/healthz`. It should say `{"ok": true}`. If not, look at **Deployments** › **View logs**.
5. Run `python scripts/golive.py` again. Press Enter through the questions you already answered, and paste the Railway address at **Flask server address**. Then copy the updated `.env.production` into Railway's **Raw Editor** again.
6. Sign in at `https://<railway address>/studio-…/login` (your hidden address from step 1 of the script) with the live admin and the 6-digit code. Check the content, then press **Publish**.

`railway.json` in the repo already tells Railway how to start the app and to run database updates on each deploy, so you don't have to type any commands there.

<details><summary>Using Render instead of Railway</summary>

render.com › **New** › **Web Service** › pick the repo. Build command: `pip install -r requirements.txt`. Start command: `flask db upgrade && gunicorn wsgi:app`. Under **Environment** › **Add from .env**, paste `.env.production`. The free plan sleeps when idle, so the first booking after a quiet spell takes about 30 seconds.
</details>

## Part 6. Put the public site on Netlify (10 min)

1. Run this on your computer:
   ```bash
   python scripts/golive.py export
   ```
   It writes the published site into `site/`, then asks **"Commit and push?"** › **Y**.
2. [app.netlify.com](https://app.netlify.com) › **Add new project** › **Import an existing project** › **GitHub** › pick `shreyysk/jupirastudio`.
3. Set **Base directory** to `site`. Leave **Build command** empty and **Publish directory** as `site`. Then click **Deploy**.
4. Copy the Netlify address, e.g. `https://jupirastudio.netlify.app`. To use your own domain: **Domain management** › **Add a domain**, then follow Netlify's DNS steps.
5. Run `python scripts/golive.py` again and paste that address at **Public site address**. Copy `.env.production` into Railway's Raw Editor again; this lets Railway accept bookings from Netlify.
6. Run `python scripts/golive.py export` again so the share cards and sitemap use the real address.
7. Test it: open the Netlify site and send a booking with a file attached. It should show up in the admin under **Requests**, and an email should arrive.

## Every time you change the site later

Edit in the admin › **Publish** › on your computer run `python scripts/golive.py export` › **Y**. Netlify updates within a minute.

## All values at a glance

| Setting | What it is | Where it comes from | Goes into |
|---|---|---|---|
| `SECRET_KEY` | random secret | made by the script | Railway |
| `ADMIN_URL_PREFIX` | hidden admin path | made by the script | Railway (write it down) |
| `APP_ENV`, `FLASK_APP`, `TRUSTED_PROXIES` | fixed values | the script | Railway |
| `DATABASE_URL` | database | Neon › Connect | Railway |
| `STORAGE_BACKEND=s3`, `S3_REGION=auto` | fixed values | the script | Railway |
| `S3_ENDPOINT_URL` | `https://<Account ID>.r2.cloudflarestorage.com` | made from the Account ID | Railway |
| `S3_BUCKET`, `S3_PRIVATE_BUCKET` | bucket names | R2 › Create bucket | Railway |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | bucket keys | R2 › Manage API tokens | Railway |
| `S3_PUBLIC_URL` | public bucket address | bucket › Settings › Public Development URL | Railway |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_SECURITY` | `smtp.gmail.com`, `587`, `starttls` | the script | Railway |
| `MAIL_USERNAME`, `MAIL_FROM` | your Gmail | you | Railway |
| `MAIL_PASSWORD` | Gmail app password | Google › App passwords | Railway |
| `MAIL_ALERT_TO` | who gets alerts | you | Railway |
| `SITE_URL` | Netlify address | Netlify | Railway |
| `PUBLIC_API_URL` | Railway address | Railway › Generate Domain | Railway, and the Netlify export |

Netlify itself needs no settings. Everything it needs is inside the exported `site/` folder.

## If something goes wrong

- `flask check-config` lists what is set and what is missing. To check the live settings: `JUPIRA_ENV_FILE=.env.production flask check-config` (Windows PowerShell: `$env:JUPIRA_ENV_FILE=".env.production"; flask check-config`).
- **The booking form on Netlify says "Could not send"**: check that `SITE_URL` on Railway is exactly the Netlify address, and that you exported after setting `PUBLIC_API_URL`.
- **No emails**: use **Send a test email** on the admin's account page, which shows Gmail's error.
- **Forgot your password**: use **Forgot password?** on the sign-in page. If email isn't set up, on your computer run `JUPIRA_ENV_FILE=.env.production flask set-password <username>`.
