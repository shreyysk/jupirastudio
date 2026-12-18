#!/usr/bin/env python3
"""One-command setup for your computer (Windows, macOS, Linux).

    python scripts/setup.py

It will:
1. make a virtual environment in .venv and install the requirements,
2. write .env with a random SECRET_KEY and a random hidden admin address (only if .env is missing),
3. create the database (SQLite by default, or DATABASE_URL from .env) and load the sample content,
4. ask for your admin name and password and show the authenticator QR code.

Run it again any time: it skips what is already done.
"""
import os
import re
import secrets
import subprocess
import sys
import venv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV = os.path.join(ROOT, ".venv")
BIN = os.path.join(VENV, "Scripts" if os.name == "nt" else "bin")
PY = os.path.join(BIN, "python.exe" if os.name == "nt" else "python")


def step(text):
    print(f"\n==> {text}", flush=True)


def run(*args, **kw):
    env = {**os.environ, "FLASK_APP": "wsgi.py"}
    return subprocess.run([PY, "-m", *args], cwd=ROOT, env=env, check=True, **kw)


def make_env():
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        print(".env already exists, keeping it.")
        return
    with open(os.path.join(ROOT, ".env.example"), encoding="utf-8") as fh:
        text = fh.read()
    prefix = "/studio-" + secrets.token_urlsafe(9).replace("_", "").replace("-", "").lower()[:10]
    text = re.sub(r"^SECRET_KEY=.*$", "SECRET_KEY=" + secrets.token_urlsafe(48), text, flags=re.M)
    text = re.sub(r"^ADMIN_URL_PREFIX=.*$", "ADMIN_URL_PREFIX=" + prefix, text, flags=re.M)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"Wrote .env (secret key and hidden admin address {prefix}). Keep this file private.")


def main():
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 or newer is needed.")
    os.chdir(ROOT)

    step("Python environment (.venv)")
    if not os.path.exists(PY):
        venv.EnvBuilder(with_pip=True).create(VENV)
    run("pip", "install", "--quiet", "--upgrade", "pip")
    run("pip", "install", "--quiet", "-r", "requirements-dev.txt")

    step("Settings (.env)")
    make_env()

    step("Database")
    run("flask", "db", "upgrade")
    run("flask", "seed")

    step("Admin account")
    out = subprocess.run([PY, "-c", "from jupira import create_app; from jupira.models import AdminUser;"
                          "app=create_app(); ctx=app.app_context(); ctx.push(); print(AdminUser.query.count())"],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    if out.stdout.strip().splitlines()[-1] != "0":
        print("An admin already exists. Add more with: flask create-admin")
    else:
        run("flask", "create-admin")

    step("Done")
    if os.environ.get("JUPIRA_FROM_START"):
        return
    activate = r".venv\Scripts\activate" if os.name == "nt" else "source .venv/bin/activate"
    print(f"Start the site with:\n    {activate}\n    flask run\nThen open http://127.0.0.1:5000/ "
          "(and the admin address printed above).\nCheck what is still missing for going live with:  flask check-config")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"\nA step failed: {' '.join(map(str, e.cmd))}")
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
