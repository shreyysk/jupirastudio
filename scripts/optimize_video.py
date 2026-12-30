"""Make one uploaded film light for the web. Run by the "Optimize video" workflow.

    python scripts/optimize_video.py https://api.example.com JOB

Asks the admin server for the film, makes the full web version, an 8-second silent loop and a cover picture, puts them
in the bucket and tells the server. Needs Python and ffmpeg. The log is public: print no names and no links.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LOOP_SECONDS = 8
SHORT = 15  # a light clip up to this long is most likely a loop already
AGENT = {"User-Agent": "jupira-video-bot"}


class Stop(Exception):
    """A reason the admin can read."""


# ---------- talking to the server and the bucket ----------

def github_token(audience):
    """GitHub's signed word that this workflow is asking. Short-lived, so each call gets a new one."""
    req = urllib.request.Request(f"{os.environ['ACTIONS_ID_TOKEN_REQUEST_URL']}&audience={urllib.parse.quote(audience, safe='')}", headers={
        **AGENT, "Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["value"]


def patiently(work, tries=6, wait=10):
    """The free server may be asleep or restarting, and connections drop."""
    for n in range(tries):
        try:
            return work()
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429 or n == tries - 1:
                raise
            print(f"The server answered {e.code}; trying again.", flush=True)
        except OSError as e:
            if n == tries - 1:
                raise
            print(f"No connection ({type(e).__name__}); trying again.", flush=True)
        time.sleep(wait * (n + 1))


def ask(server, job, step, body=None):
    return ask_path(server, f"video-jobs/{job}/{step}", body)


def ask_path(server, path, body=None):
    def call():
        req = urllib.request.Request(f"{server}/{path}", data=json.dumps(body or {}).encode(), method="POST",
                                     headers={**AGENT, "Content-Type": "application/json",
                                              "Authorization": "Bearer " + github_token(server)})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    try:
        return patiently(call)
    except urllib.error.HTTPError as e:
        try:
            answer = json.loads(e.read())
        except ValueError:
            answer = {}
        if answer.get("gone"):
            print("The film was deleted in the admin, so there is nothing to do.")
            sys.exit(0)
        raise Stop(answer.get("error") or f"The admin server answered {e.code}.") from None


def download(url, path, size):
    def call():
        have = path.stat().st_size if path.exists() else 0
        if size and have >= size:
            return
        req = urllib.request.Request(url, headers={**AGENT, **({"Range": f"bytes={have}-"} if have else {})})
        with urllib.request.urlopen(req, timeout=120) as r, open(path, "ab" if r.status == 206 else "wb") as out:
            while chunk := r.read(4 * 1024 * 1024):
                out.write(chunk)
        if size and path.stat().st_size < size:
            raise ConnectionError("The download broke off")
    patiently(call)


def upload(link, path):
    def call():
        with open(path, "rb") as fh:
            req = urllib.request.Request(link["url"], data=fh, method="PUT", headers={
                **link["headers"], "Content-Length": str(path.stat().st_size)})
            with urllib.request.urlopen(req, timeout=600):
                pass
    patiently(call)


# ---------- looking at the film ----------

def run(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, stdout=subprocess.PIPE).stdout


def probe(path):
    try:
        data = json.loads(run("ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path))
    except subprocess.CalledProcessError:
        raise Stop("The file is damaged or not a real video. Export it again and upload the new file.") from None
    # A cover picture inside the file also counts as a video stream.
    video = next((s for s in data["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise Stop("There is no picture in this file, only sound.")
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    seconds = float(data["format"].get("duration") or video.get("duration") or 0)
    if not seconds:
        raise Stop("The file is damaged: it does not say how long it is. Export it again and upload the new file.")
    return {"video": video, "audio": audio, "seconds": seconds, "format": data["format"]["format_name"],
            "quicktime": data["format"].get("tags", {}).get("major_brand", "").strip() == "qt",
            "mbps": int(data["format"]["size"]) * 8 / seconds / 1e6}


def rate(text):
    top, _, bottom = (text or "0").partition("/")
    return float(top) / float(bottom or 1) if float(bottom or 1) else 0


def quick_start(path):
    """Can it play before it is all downloaded? In an MP4 the "moov" box must come before the pictures ("mdat")."""
    with open(path, "rb") as fh:
        while len(head := fh.read(8)) == 8:
            size, kind = int.from_bytes(head[:4], "big"), head[4:]
            if kind in (b"moov", b"mdat"):
                return kind == b"moov"
            used = 8
            if size == 1:
                size, used = int.from_bytes(fh.read(8), "big"), 16
            if size < used:
                return False
            fh.seek(size - used, 1)
    return False


def plays_well(info, side, mbps):
    """H.264 that every phone and computer plays, at a sensible size."""
    v, a = info["video"], info["audio"]
    return (v["codec_name"] == "h264" and v.get("pix_fmt") in ("yuv420p", "yuvj420p") and max(v["width"], v["height"]) <= side
            and info["mbps"] <= mbps and rate(v.get("avg_frame_rate")) <= 31 and "mp4" in info["format"]
            and (a is None or a["codec_name"] == "aac"))


def samples(path, seconds):
    """The film as tiny grey pictures: [(second, brightness, contrast, detail, movement)]."""
    w, h = 64, 36
    fps = min(4, 3000 / seconds)
    raw = run("ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-vf", f"fps={fps},scale={w}:{h},format=gray",
              "-f", "rawvideo", "-")
    out, last = [], None
    for n in range(len(raw) // (w * h)):
        f = raw[n * w * h:(n + 1) * w * h]
        mean = sum(f) / len(f)
        contrast = (sum(p * p for p in f) / len(f) - mean * mean) ** .5
        detail = sum(abs(a - b) for a, b in zip(f, f[1:])) / len(f)
        moved = sum(abs(a - b) for a, b in zip(f, last)) / len(f) if last else 0
        out.append((n / fps, mean, contrast, detail, moved))
        last = f
    return out


def dull(s):
    """Black, white, or one flat color: a fade or an empty frame."""
    return s[1] < 18 or s[1] > 238 or s[2] < 7


def best_loop(frames, seconds):
    """Where the liveliest stretch without fades starts. The first and last bits are left out: titles and credits."""
    if seconds <= LOOP_SECONDS + 2:
        return 0
    end = seconds - LOOP_SECONDS
    starts = [s[0] for s in frames if min(seconds * .05, end) <= s[0] <= max(seconds * .92 - LOOP_SECONDS, min(seconds * .05, end))]

    def score(start):
        part = [s for s in frames if start <= s[0] < start + LOOP_SECONDS]
        return sum((-60 if dull(s) else s[2] / 2 + 2 * min(s[4], 20)) for s in part) / max(1, len(part))
    return max(starts, key=score, default=min(seconds * .3, end))


def best_cover(frames, seconds):
    """A clear, well-lit, still moment."""
    middle = [s for s in frames if seconds * .05 <= s[0] <= seconds * .92] or frames
    return max(middle, key=lambda s: (-1000 if dull(s) else 0) + s[2] + 2 * s[3] - .2 * abs(s[1] - 115) - .5 * min(s[4], 30),
               default=(seconds / 2,))[0]


# ---------- making the light files ----------

def look(info, side, pixels="yuv420p"):
    """Fit inside side x side, and turn phone HDR into normal colors, which would look grey otherwise."""
    v, steps = info["video"], []
    if v.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        steps.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                     "zscale=t=bt709:m=bt709:r=tv")
    if v.get("sample_aspect_ratio", "1:1") not in ("1:1", "0:1", "N/A"):
        steps.append("scale=iw*sar:ih,setsar=1")
    steps.append(f"scale='min({side},iw)':'min({side},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2")
    return ",".join(steps + [f"format={pixels}"])


H264 = ["-fpsmax", "30", "-c:v", "libx264", "-profile:v", "high"]
# No details from the camera are kept: phones write the place of filming into the file.
MP4 = ["-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn", "-movflags", "+faststart", "-y"]


def make_film(src, info, out):
    preset = "slow" if info["seconds"] < 20 * 60 else "medium"
    run("ffmpeg", "-v", "error", "-i", src, "-map", f"0:{info['video']['index']}", "-map", "0:a:0?", "-vf", look(info, 1920), *H264,
        "-preset", preset, "-crf", "22", "-maxrate", "8M", "-bufsize", "16M", "-c:a", "aac", "-b:a", "160k", "-ac", "2", *MP4, out)


def make_quick(src, info, out):
    """Same picture and sound, only repacked so that it starts at once."""
    run("ffmpeg", "-v", "error", "-i", src, "-map", f"0:{info['video']['index']}", "-map", "0:a:0?", "-c", "copy", *MP4, out)


def make_loop(src, info, start, out):
    length = info["seconds"] if info["seconds"] <= SHORT and start == 0 else LOOP_SECONDS
    run("ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", src, "-map", f"0:{info['video']['index']}", "-an",
        "-vf", look(info, 960), *H264, "-preset", "slow", "-crf", "25", *MP4, out)


def make_cover(src, info, at, out):
    for moment in (at, 0):  # some files can't be opened at every moment
        run("ffmpeg", "-v", "error", "-ss", f"{moment:.2f}", "-i", src, "-map", f"0:{info['video']['index']}", "-frames:v", "1",
            "-vf", look(info, 1920, "yuvj420p"), "-map_metadata", "-1", "-q:v", "3", "-y", out)
        if out.exists() and out.stat().st_size:
            return
    raise Stop("No picture could be taken from this film.")


def make(src, folder, only_loop, always_extras):
    """-> ({name: file}, whole seconds). "main" takes the place of the uploaded file."""
    info = probe(src)
    v, seconds, files = info["video"], info["seconds"], {}
    print(f"{v['codec_name']}, {v['width']}x{v['height']}, {seconds:.0f} s, {info['mbps']:.1f} Mbps", flush=True)
    if only_loop:
        if not (plays_well(info, 960, 4) and info["audio"] is None and seconds <= SHORT and quick_start(src)):
            start = 0 if seconds <= SHORT else best_loop(samples(src, seconds), seconds)
            files["main"] = folder / "loop.mp4"
            make_loop(src, info, start, files["main"])
        return files, round(seconds)

    light = plays_well(info, 1920, 8.5)
    film = src
    if not light or info["quicktime"] or not quick_start(src):
        film = files["main"] = folder / "film.mp4"
        (make_quick if light else make_film)(src, info, film)
        print("Film made.", flush=True)
    if light and seconds <= SHORT and not always_extras:
        return files, round(seconds)
    frames = samples(film, seconds)
    files["loop"], files["cover"] = folder / "loop.mp4", folder / "cover.jpg"
    make_loop(src, info, best_loop(frames, seconds), files["loop"])
    make_cover(src, info, best_cover(frames, seconds), files["cover"])
    print("Loop and cover made.", flush=True)
    return files, round(seconds)


def main(server, job):
    if not re.fullmatch(r"\d{1,9}", job):
        sys.exit("The job is a number.")
    server = server.rstrip("/")
    try:
        task = ask(server, job, "start")
        if task.get("done"):
            print("Already done.")
            return
        print(f"::add-mask::{task['url']}", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            src = folder / "source"
            download(task["url"], src, task["size"])
            files, seconds = make(src, folder, task["make"] == "loop", task["always_extras"])
            if files:
                sizes = {name: path.stat().st_size for name, path in files.items()}
                print("MB:", {name: round(n / 1e6, 1) for name, n in sizes.items()}, flush=True)
                links = ask(server, job, "links", {"sizes": sizes})["links"]
                for name, link in links.items():
                    print(f"::add-mask::{link['url']}", flush=True)
                    upload(link, files[name])
            ask(server, job, "finish", {"seconds": seconds})
        print("Done.")
    except Exception as e:  # noqa: BLE001 - whatever happened, the admin should not wait for nothing
        why = str(e) if isinstance(e, Stop) else "The film could not be converted. Try again, or export it as MP4 (H.264) first." \
            if isinstance(e, subprocess.CalledProcessError) else "The connection broke off. Try again."
        try:
            ask(server, job, "fail", {"why": why})
        except (Stop, OSError):
            print("The admin server could not be told.")
        sys.exit(f"::error::{why} ({type(e).__name__})")


if __name__ == "__main__":
    main(*sys.argv[1:3])
