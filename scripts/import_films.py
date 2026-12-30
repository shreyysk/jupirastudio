"""Put films from Google Drive on the site. Run by the "Import films" workflow.

    python scripts/import_films.py https://api.example.com

The list of films is the workflow's "films" input, a JSON list. Each film:
    {"drive": file id, "size": its bytes, "title": "...", "category": "Ads",
     "cover": 12.5,            second of the film to use as its cover
     "trailer": [3.8, 12.8],   where the pieces of the silent trailer start; [] = the whole film (short ones only)
     "crop": "978:550:150:86"  optional, ffmpeg's width:height:x:y, to cut a border off}
The Drive files must be shared with "anyone with the link". A work that already has the title gets the new files and category; otherwise
a work is added. When all are in, only these works go live. The "hide" input is a JSON list of titles to take
off the site. The log is public: it prints no names and no links.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from optimize_video import H264, MP4, Stop, ask_path, download, look, make_cover, make_film, make_loop, make_quick, plays_well, \
    probe, quick_start, run, upload

PIECE = 2.2  # seconds of each piece of a trailer


def read_inputs():
    # Straight from the event file: an input used in the workflow's env or run would be printed in the log.
    inputs = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["inputs"]
    films, hide = json.loads(inputs["films"]), json.loads(inputs.get("hide") or "[]")
    for f in films:
        if not re.fullmatch(r"[\w-]{20,80}", f["drive"]) or not re.fullmatch(r"\d+(:\d+){3}|", f.get("crop", "")):
            raise Stop("The list of films is not right.")
        f["size"], f["cover"], f["trailer"] = int(f["size"]), float(f["cover"]), [float(t) for t in f["trailer"]]
    return films, hide


def make_trailer(src, info, starts, out):
    if not starts:
        return make_loop(src, info, 0, out)
    shape = look(info, 960)
    cuts = [f"[0:{info['video']['index']}]trim={t:.3f}:{t + PIECE:.3f},setpts=PTS-STARTPTS,{shape}[v{n}]" for n, t in enumerate(starts)]
    joined = "".join(f"[v{n}]" for n in range(len(starts))) + f"concat=n={len(starts)}:v=1[out]"
    run("ffmpeg", "-v", "error", "-i", src, "-filter_complex", ";".join([*cuts, joined]), "-map", "[out]", "-an", *H264,
        "-preset", "slow", "-crf", "25", *MP4, out)


def make(film, folder):
    src = folder / "source"
    download(f"https://drive.usercontent.google.com/download?id={film['drive']}&export=download&confirm=t", src, film["size"])
    if film.get("crop"):
        cropped = folder / "cropped.mp4"
        run("ffmpeg", "-v", "error", "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-vf", f"crop={film['crop']}", *H264,
            "-preset", "medium", "-crf", "18", "-c:a", "copy", *MP4, cropped)
        src = cropped
    info = probe(src)
    files = {"main": folder / "film.mp4", "loop": folder / "loop.mp4", "cover": folder / "cover.jpg"}
    (make_quick if plays_well(info, 1920, 8.5) else make_film)(src, info, files["main"])
    make_trailer(src, info, film["trailer"], files["loop"])
    make_cover(src, info, film["cover"], files["cover"])
    if not quick_start(files["main"]):
        raise Stop("A film could not be made ready for the web.")
    return files, max(1, round(info["seconds"]))


def main(server):
    server, ids = server.rstrip("/"), []
    films, hide = read_inputs()
    for n, film in enumerate(films, 1):
        with tempfile.TemporaryDirectory() as tmp:
            files, seconds = make(film, Path(tmp))
            sizes = {name: path.stat().st_size for name, path in files.items()}
            print(f"Film {n} of {len(films)}: {seconds} s, MB:", {k: round(v / 1e6, 1) for k, v in sizes.items()}, flush=True)
            answer = ask_path(server, "film-imports/links", {"sizes": sizes})
            for name, link in answer["links"].items():
                print(f"::add-mask::{link['url']}", flush=True)
                upload(link, files[name])
            ids.append(ask_path(server, "film-imports/finish", {"ticket": answer["ticket"], "title": film["title"],
                                                                "category": film["category"], "seconds": seconds})["id"])
    done = ask_path(server, "film-imports/publish", {"ids": ids, "hide": hide})
    print("Published." if done["site_update"] else "Published on the server. Now run the Publish site workflow by hand.")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as e:  # noqa: BLE001 - the full error could hold a name or a link, and the log is public
        sys.exit(f"::error::{e if isinstance(e, Stop) else 'A film could not be fetched, made or sent.'} ({type(e).__name__})")
