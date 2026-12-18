#!/usr/bin/env python3
"""Start the site on your own computer. Double-click start.bat (Windows) or start.command (Mac).

The first time it sets everything up (about 2 minutes) and asks you to make your admin login.
After that it just starts. No accounts, no internet services: it uses a database file and a
folder on this computer. Press Ctrl+C in this window to stop the site.
"""
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIN = os.name == "nt"
PY = os.path.join(ROOT, ".venv", "Scripts" if WIN else "bin", "python.exe" if WIN else "python")
URL = "http://127.0.0.1:5000"


def say(text=""):
    print(text, flush=True)


def admin_prefix():
    try:
        with open(os.path.join(ROOT, ".env"), encoding="utf-8") as fh:
            m = re.search(r"^ADMIN_URL_PREFIX=(\S+)", fh.read(), re.M)
            return m.group(1) if m else None
    except OSError:
        return None


def main():
    os.chdir(ROOT)
    if sys.version_info < (3, 11):
        say("This needs Python 3.11 or newer. Get it from https://www.python.org/downloads/")
        input("Press Enter to close.")
        sys.exit(1)

    first_time = not (os.path.exists(PY) and os.path.exists(os.path.join(ROOT, ".env")))
    if first_time:
        say("=" * 64)
        say(" First start: setting everything up. This takes 1-3 minutes.")
        say(" At the end you choose an admin name and password, and scan a")
        say(" QR code with an authenticator app on your phone.")
        say("=" * 64)
        r = subprocess.run([sys.executable, os.path.join("scripts", "setup.py")], env={**os.environ, "JUPIRA_FROM_START": "1"})
        if r.returncode != 0:
            say("\nSetup did not finish. Read the message above, fix it, and start again.")
            input("Press Enter to close.")
            sys.exit(1)
    else:
        # Pick up any database changes from a newer version of the code.
        subprocess.run([PY, "-m", "flask", "db", "upgrade"], env={**os.environ, "FLASK_APP": "wsgi.py"},
                       stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    prefix = admin_prefix()
    say("")
    say("=" * 64)
    say(" Jupira Studio is running on this computer.")
    say(f"   Your site:   {URL}/")
    if prefix:
        say(f"   Your admin:  {URL}{prefix}/login")
    say(" Only you can see it. Keep this window open; close it (or press")
    say(" Ctrl+C) to stop the site.")
    say("=" * 64)
    say("")
    threading.Thread(target=lambda: (time.sleep(2.5), webbrowser.open(URL + "/")), daemon=True).start()
    try:
        subprocess.run([PY, "-m", "flask", "run", "--port", "5000"], env={**os.environ, "FLASK_APP": "wsgi.py"})
    except KeyboardInterrupt:
        pass
    say("\nThe site is stopped. Double-click start again any time.")


if __name__ == "__main__":
    main()
