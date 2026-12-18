"""Template filters for admin-edited text. Everything is escaped first."""
import re
import unicodedata

from markupsafe import Markup, escape

_ACCENT = re.compile(r"\*(.+?)\*")


def rich(value):
    """Escape, then turn *word* into an accent highlight and newlines into <br>."""
    safe = str(escape(value or ""))
    safe = _ACCENT.sub(r'<em class="hl">\1</em>', safe)
    safe = safe.replace("\r\n", "\n").replace("\n", "<br>")
    return Markup(safe)


def initials(name):
    return "".join(w[0] for w in (name or "").split() if w)[:2].upper()


def headline_words(line1, line2, accent_last=2):
    """Words of the hero headline, with the last `accent_last` words of line two highlighted."""
    words = []
    first = (line1 or "").split()
    second = (line2 or "").split()
    for w in first:
        words.append({"text": w, "accent": False})
    words.append({"br": True})
    for i, w in enumerate(second):
        words.append({"text": w, "accent": i >= len(second) - accent_last})
    out, k = [], 0
    for w in words:
        if w.get("br"):
            out.append(w)
            continue
        w["delay"] = round(0.15 + k * 0.08, 2)
        out.append(w)
        k += 1
    return out


def slugify(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:120] or "work"
