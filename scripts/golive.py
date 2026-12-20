#!/usr/bin/env python3
"""Guided go-live. Asks for one value at a time, tells you where to find it, and checks it.

    python scripts/golive.py            fill in / update the live settings, then set up the live database
    python scripts/golive.py export     write the live site into site/ for Netlify, then commit and push

The live settings are saved in .env.production. It is never committed: it holds passwords.
Paste its contents into your Flask host's environment variables (Railway: Variables > Raw Editor;
Render: Environment > Add from .env).

Run it again any time. It keeps what you entered before, so press Enter to keep a value.
Type "later" to leave a value empty for now.
"""
import getpass
import os
import re
import secrets
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(ROOT, ".env.production")
VENV_PY = os.path.join(ROOT, ".venv", "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python")

B, D, G, R, Y, X = ("\033[1m", "\033[2m", "\033[32m", "\033[31m", "\033[33m", "\033[0m") if sys.stdout.isatty() else ("",) * 6


# ---------- small helpers ----------

def title(n, text):
    print(f"\n{B}━━ Step {n}. {text} ━━{X}")


def info(text):
    for line in text.strip("\n").splitlines():
        print(f"  {D}{line}{X}")


def ok(text):
    print(f"  {G}✓ {text}{X}")


def bad(text):
    print(f"  {R}✗ {text}{X}")


def yes(question, default=True):
    hint = "Y/n" if default else "y/N"
    while True:
        a = input(f"  {question} [{hint}] ").strip().lower()
        if not a:
            return default
        if a in ("y", "yes"):
            return True
        if a in ("n", "no"):
            return False


def mask(value):
    if not value:
        return ""
    return value[:4] + "…" + value[-2:] if len(value) > 10 else "…"


def ask(label, current="", secret=False, check=None, allow_later=True, clean=None):
    """Prompt until the value passes `check` (a function returning an error text or None)."""
    while True:
        shown = mask(current) if secret else current
        prompt = f"  {B}{label}{X}" + (f" [{shown}]" if shown else "") + ": "
        raw = getpass.getpass(prompt) if secret else input(prompt)
        raw = raw.strip()
        if not raw:
            if current:
                return current
            if allow_later:
                return ""
            bad("This one is needed.")
            continue
        if raw.lower() == "later" and allow_later:
            return ""
        value = clean(raw) if clean else raw
        err = check(value) if check else None
        if err:
            bad(err)
            continue
        return value


def read_env(path):
    values = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"^([A-Z0-9_]+)=(.*)$", line.rstrip("\n"))
                if m:
                    values[m.group(1)] = m.group(2)
    return values


ORDER = [
    ("Basics", ["APP_ENV", "FLASK_APP", "SECRET_KEY", "ADMIN_URL_PREFIX", "TRUSTED_PROXIES"]),
    ("Database", ["DATABASE_URL"]),
    ("Files", ["STORAGE_BACKEND", "S3_BUCKET", "S3_ENDPOINT_URL", "S3_REGION", "S3_ACCESS_KEY_ID",
               "S3_SECRET_ACCESS_KEY", "S3_PUBLIC_URL", "S3_PRIVATE_BUCKET"]),
    ("Email alerts", ["MAIL_SERVER", "MAIL_PORT", "MAIL_SECURITY", "MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_FROM",
                      "MAIL_ALERT_TO"]),
    ("Addresses", ["SITE_URL", "PUBLIC_API_URL"]),
]


def write_env(values):
    lines = ["# Live settings made by scripts/golive.py. NEVER commit this file.",
             "# Paste everything below into your Flask host's environment variables.", ""]
    used = set()
    for section, keys in ORDER:
        lines.append(f"# {section}")
        for k in keys:
            if values.get(k):
                lines.append(f"{k}={values[k]}")
                used.add(k)
        lines.append("")
    for k, v in values.items():
        if k not in used and v:
            lines.append(f"{k}={v}")
    with open(ENV_FILE, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines).rstrip() + "\n")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass


def flask(*args, check=True):
    env = {**os.environ, "FLASK_APP": "wsgi.py", "JUPIRA_ENV_FILE": ENV_FILE}
    return subprocess.run([sys.executable, "-m", "flask", *args], cwd=ROOT, env=env, check=check)


# ---------- checks ----------

def check_https(v):
    if not re.match(r"^https://[^/\s]+$", v):
        return "Use the address only, starting with https:// and with no / at the end, e.g. https://jupirastudio.netlify.app"
    return None


def check_database(url):
    if not re.match(r"^postgres(ql)?://", url):
        return "It should start with postgresql:// (copy the whole connection string)."
    print(f"  {D}Testing the connection…{X}", flush=True)
    try:
        from sqlalchemy import create_engine, text
        u = "postgresql+psycopg://" + url.split("://", 1)[1]
        eng = create_engine(u, connect_args={"connect_timeout": 10})
        with eng.connect() as c:
            c.execute(text("select 1"))
        eng.dispose()
    except Exception as e:  # noqa: BLE001
        return f"Could not connect: {str(e).splitlines()[0][:200]}"
    ok("Connected to the database.")
    return None


def check_bucket(values, bucket):
    try:
        import boto3
        from botocore.config import Config
        s3 = boto3.client("s3", endpoint_url=values["S3_ENDPOINT_URL"] or None, region_name=values["S3_REGION"] or None,
                          aws_access_key_id=values["S3_ACCESS_KEY_ID"], aws_secret_access_key=values["S3_SECRET_ACCESS_KEY"],
                          config=Config(signature_version="s3v4", connect_timeout=10, retries={"max_attempts": 2}))
        s3.put_object(Bucket=bucket, Key="_jupira_check.txt", Body=b"ok", ContentType="text/plain")
        s3.delete_object(Bucket=bucket, Key="_jupira_check.txt")
    except Exception as e:  # noqa: BLE001
        return f"Could not write to bucket {bucket!r}: {str(e).splitlines()[0][:200]}"
    return None


def check_smtp(values):
    import smtplib
    import ssl
    print(f"  {D}Signing in to the mail server…{X}", flush=True)
    try:
        ctx = ssl.create_default_context()
        port = int(values["MAIL_PORT"])
        if values["MAIL_SECURITY"] == "ssl":
            server = smtplib.SMTP_SSL(values["MAIL_SERVER"], port, timeout=15, context=ctx)
        else:
            server = smtplib.SMTP(values["MAIL_SERVER"], port, timeout=15)
        with server:
            if values["MAIL_SECURITY"] == "starttls":
                server.starttls(context=ctx)
            server.login(values["MAIL_USERNAME"], values["MAIL_PASSWORD"])
    except Exception as e:  # noqa: BLE001
        return f"Could not sign in: {str(e)[:200]}"
    return None


def check_email(v):
    return None if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v) else "That doesn't look like an email address."


# ---------- the walk-through ----------

def setup():
    v = read_env(ENV_FILE)
    v.setdefault("APP_ENV", "production")
    v.setdefault("FLASK_APP", "wsgi.py")
    v.setdefault("TRUSTED_PROXIES", "1")

    print(f"""{B}Jupira Studio: going live{X}
This asks for each value, tells you where to find it, and tests it.
Press Enter to keep the value in [brackets]. Type "later" to skip one for now.
Everything is saved in {B}.env.production{X} (never committed).""")

    # 1. secrets made for you
    title(1, "Secret key and hidden admin address (made for you)")
    if not v.get("SECRET_KEY"):
        v["SECRET_KEY"] = secrets.token_urlsafe(48)
    if not v.get("ADMIN_URL_PREFIX"):
        v["ADMIN_URL_PREFIX"] = "/studio-" + re.sub(r"[^a-z0-9]", "", secrets.token_urlsafe(12).lower())[:10]
    ok("SECRET_KEY is set (a long random string).")
    ok(f"Your admin will live at  <your server>{v['ADMIN_URL_PREFIX']}/login   (write this down, keep it private)")

    write_env(v)
    # 2. database
    title(2, "Database (Neon Postgres)")
    info("""
1. Open https://console.neon.tech and sign up (free).
2. Click "New project". Name it jupira, pick the region closest to you (e.g. Asia Pacific Singapore), Create.
3. On the project page click "Connect". Copy the connection string.
   It looks like  postgresql://neondb_owner:xxxx@ep-xxxx.aws.neon.tech/neondb?sslmode=require""")
    v["DATABASE_URL"] = ask("Paste the connection string", v.get("DATABASE_URL", ""), secret=True, check=check_database,
                            clean=lambda s: s.strip().strip('"').strip("'").removeprefix("psql "))
    if not v["DATABASE_URL"]:
        info("Skipped. Without it the live server would use a SQLite file, which needs a persistent disk.")

    write_env(v)
    # 3. files
    title(3, "Where uploaded videos and images live (Cloudflare R2)")
    use_r2 = yes("Use Cloudflare R2? (recommended; say no to keep files on the server's disk)",
                 default=v.get("STORAGE_BACKEND", "s3") == "s3")
    if use_r2:
        v["STORAGE_BACKEND"] = "s3"
        v["S3_REGION"] = "auto"
        info("""
1. Open https://dash.cloudflare.com and sign in (free account is fine).
2. Left menu: "R2 Object Storage". The first time, click through the free plan (it asks for a card; 10 GB is free).
3. On the R2 overview page, copy your "Account ID" (32 letters and numbers, on the right side).""")
        acct = ask("Account ID", (re.search(r"https://([0-9a-f]{32})\.", v.get("S3_ENDPOINT_URL", "")) or [None, ""])[1],
                   check=lambda s: None if re.fullmatch(r"[0-9a-f]{32}", s) else "It is 32 characters, 0-9 and a-f.",
                   allow_later=False, clean=str.lower)
        v["S3_ENDPOINT_URL"] = f"https://{acct}.r2.cloudflarestorage.com"
        info("""
4. Click "Create bucket". Name: jupira-media. Location: Automatic. Create.
5. Create a second bucket: jupira-private (for files visitors send; it stays private).""")
        v["S3_BUCKET"] = ask("Public bucket name", v.get("S3_BUCKET") or "jupira-media", allow_later=False)
        v["S3_PRIVATE_BUCKET"] = ask("Private bucket name", v.get("S3_PRIVATE_BUCKET") or "jupira-private")
        info(f"""
6. Back on the R2 overview page: "Manage API tokens" (right side) > "Create Account API token".
   Name: jupira-site. Permissions: "Object Read & Write".
   Specify buckets: "Apply to specific buckets only" > {v['S3_BUCKET']} and {v['S3_PRIVATE_BUCKET'] or '(none)'}.
   Click "Create Account API Token". Copy "Access Key ID" and "Secret Access Key" (shown only once).""")
        while True:
            v["S3_ACCESS_KEY_ID"] = ask("Access Key ID", v.get("S3_ACCESS_KEY_ID", ""), allow_later=False)
            v["S3_SECRET_ACCESS_KEY"] = ask("Secret Access Key", v.get("S3_SECRET_ACCESS_KEY", ""), secret=True,
                                            allow_later=False)
            print(f"  {D}Testing the buckets…{X}", flush=True)
            errs = [e for e in (check_bucket(v, v["S3_BUCKET"]),
                                check_bucket(v, v["S3_PRIVATE_BUCKET"]) if v["S3_PRIVATE_BUCKET"] else None) if e]
            if not errs:
                ok("Both buckets work." if v["S3_PRIVATE_BUCKET"] else "The bucket works.")
                break
            for e in errs:
                bad(e)
            if not yes("Try the keys again?"):
                break
        info(f"""
7. Open bucket {v['S3_BUCKET']} > Settings > "Public Development URL" > Enable (type "allow").
   Copy the address, like https://pub-xxxxxxxx.r2.dev
   (Later you can add your own domain there under "Custom Domains", e.g. https://media.jupirastudio.com.)
   Do NOT do this for {v['S3_PRIVATE_BUCKET'] or 'the private bucket'}.""")
        v["S3_PUBLIC_URL"] = ask("Public address of the bucket", v.get("S3_PUBLIC_URL", ""), check=check_https,
                                 clean=lambda s: s.rstrip("/"))
    else:
        v["STORAGE_BACKEND"] = "local"
        for k in ("S3_BUCKET", "S3_ENDPOINT_URL", "S3_REGION", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY",
                  "S3_PUBLIC_URL", "S3_PRIVATE_BUCKET"):
            v.pop(k, None)
        info("Files stay on the server. Give the server a persistent disk (Railway: add a Volume at /app/instance).")

    write_env(v)
    # 4. email
    title(4, "Email when someone sends the booking form (Gmail)")
    if yes("Set up email alerts?"):
        info("""
1. Use the Gmail account that should send the alerts. Two-step verification must be on:
   https://myaccount.google.com/security > "2-Step Verification".
2. Open https://myaccount.google.com/apppasswords
   App name: Jupira website > Create. Copy the 16-letter password (spaces don't matter).""")
        v["MAIL_SERVER"], v["MAIL_PORT"], v["MAIL_SECURITY"] = "smtp.gmail.com", "587", "starttls"
        while True:
            v["MAIL_USERNAME"] = ask("Gmail address", v.get("MAIL_USERNAME", ""), check=check_email, allow_later=False)
            v["MAIL_PASSWORD"] = ask("App password (16 letters)", v.get("MAIL_PASSWORD", ""), secret=True,
                                     allow_later=False, clean=lambda s: s.replace(" ", ""),
                                     check=lambda s: None if re.fullmatch(r"[a-zA-Z]{16}", s) else "It is 16 letters.")
            err = check_smtp(v)
            if not err:
                ok("Gmail accepted the password.")
                break
            bad(err)
            if not yes("Try again?"):
                break
        v["MAIL_FROM"] = v["MAIL_USERNAME"]
        v["MAIL_ALERT_TO"] = ask("Send new-request emails to (comma separated)", v.get("MAIL_ALERT_TO") or v["MAIL_USERNAME"],
                                 check=lambda s: next((f"Not an email: {e}" for e in s.split(",") if check_email(e.strip())), None))
    else:
        for k in ("MAIL_SERVER", "MAIL_PORT", "MAIL_SECURITY", "MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_FROM", "MAIL_ALERT_TO"):
            v.pop(k, None)

    write_env(v)
    # 5. addresses
    title(5, "Web addresses")
    info("""
The public site's address on Netlify (or your own domain), e.g. https://jupirastudio.netlify.app
If you haven't made the Netlify site yet, type later and run this script again afterwards.""")
    v["SITE_URL"] = ask("Public site address", v.get("SITE_URL", ""), check=check_https, clean=lambda s: s.rstrip("/"))
    info("""
The Flask server's address (Railway: service > Settings > Networking > "Generate Domain"),
e.g. https://jupira-production.up.railway.app . Type later if it isn't deployed yet.""")
    v["PUBLIC_API_URL"] = ask("Flask server address", v.get("PUBLIC_API_URL", ""), check=check_https,
                              clean=lambda s: s.rstrip("/"))

    write_env(v)
    title(6, "Saved")
    ok(f"Wrote {ENV_FILE}")
    info("This file holds passwords. It is ignored by git; don't send it to anyone.")

    # 7. live database
    if v.get("DATABASE_URL") and yes("Set up the live database now (tables, sample content, your admin account)?"):
        title(7, "Live database")
        flask("db", "upgrade")
        flask("seed")
        out = subprocess.run([sys.executable, "-c",
                              "from jupira import create_app; from jupira.models import AdminUser; app=create_app();"
                              "app.app_context().push(); print(AdminUser.query.count())"],
                             cwd=ROOT, env={**os.environ, "JUPIRA_ENV_FILE": ENV_FILE}, capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip().splitlines()[-1] == "0":
            info("Now make your admin login. Have your phone's authenticator app ready (Google Authenticator, Authy…).")
            flask("create-admin")
        else:
            ok("An admin account already exists.")
        flask("check-config", check=False)

    title(8, "Next")
    print(f"""  1. Deploy the Flask server and paste {B}.env.production{X} into its variables (see docs/GO-LIVE.md, part 5).
  2. Put its address in PUBLIC_API_URL: run this script again.
  3. Sign in at <server>{v['ADMIN_URL_PREFIX']}/login and press Publish.
  4. Run {B}python scripts/golive.py export{X} to send the site to Netlify.""")


def export():
    if not os.path.exists(ENV_FILE):
        sys.exit("Run  python scripts/golive.py  first.")
    v = read_env(ENV_FILE)
    if not v.get("PUBLIC_API_URL"):
        print(f"{Y}PUBLIC_API_URL is empty, so the booking form on Netlify would not work. Run the setup again first.{X}")
        if not yes("Export anyway?", default=False):
            return
    if v.get("STORAGE_BACKEND") != "s3":
        print(f"{Y}Uploads are kept on the Flask server's disk, so this computer can't copy them.{X}")
        print("Instead: admin > Backup > Download static site (.zip), unzip it into site/, then commit and push.")
        if not yes("Export from here anyway (pages only, no uploaded files)?", default=False):
            return
    print(f"{B}Writing the published site into site/ …{X}")
    flask("export-static", "--out", os.path.join(ROOT, "site"))
    if not yes("Commit site/ and push it to GitHub now (Netlify then updates by itself)?"):
        print("OK. When ready:  git add site && git commit -m \"Update site\" && git push")
        return
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, check=True)  # noqa: E731
    git("add", "site")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        ok("Nothing changed since the last export.")
        return
    git("commit", "-m", "Update the public site")
    git("push")
    ok("Pushed. Netlify will publish it in a minute.")


def main():
    if os.path.exists(VENV_PY) and os.path.realpath(sys.executable) != os.path.realpath(VENV_PY):
        os.execv(VENV_PY, [VENV_PY, *sys.argv])  # use the project's packages
    try:
        import boto3  # noqa: F401
        import sqlalchemy  # noqa: F401
    except ImportError:
        sys.exit("Run  python scripts/setup.py  first (it installs what this needs).")
    os.chdir(ROOT)
    try:
        if sys.argv[1:] == ["export"]:
            export()
        elif not sys.argv[1:]:
            setup()
        else:
            print(__doc__)
    except KeyboardInterrupt:
        print("\nStopped. Steps you finished are saved; run it again to carry on.")
    except subprocess.CalledProcessError as e:
        sys.exit(f"\nA command failed: {' '.join(map(str, e.cmd[2:] if e.cmd[:1] == [sys.executable] else e.cmd))}")


if __name__ == "__main__":
    main()
