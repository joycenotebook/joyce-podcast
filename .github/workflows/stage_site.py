#!/usr/bin/env python3
"""Stage the site so GitHub Pages can finish deploying.

Pages refuses sites over 1 GB: the sync times out at 10 minutes.
Episodes published on or after the cutoff stay on their existing
github.io audio URLs. Older files stay in git, and the staged HTML
and feed point those enclosures at raw.githubusercontent.com.
Guid strings are left unchanged so apps do not see a new episode.
"""

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "_site"
CUTOFF = "2026-11-15"
RAW = "https://raw.githubusercontent.com/joycenotebook/joyce-podcast/main/audio/"
ABS = re.compile(
    r"https://joycenotebook\.github\.io/joyce-podcast/audio/([A-Za-z0-9._-]+\.mp3)"
)
REL = re.compile(r"(?<![/\w])(?:\./)?audio/([A-Za-z0-9._-]+\.mp3)")
GUID = re.compile(r"(<guid\b[^>]*>.*?</guid>)", re.I | re.S)
TEXT_SUFFIXES = {".html", ".xml", ".md", ".js", ".css"}


def keep_files():
    import json

    data = json.loads((ROOT / "episodes.json").read_text(encoding="utf-8"))
    keep = set()
    for episode in data["episodes"]:
        published = episode.get("pub_date") or ""
        if published >= CUTOFF and episode.get("file"):
            keep.add(episode["file"])
    return keep


def rewrite(text, keep):
    def sub(pattern, chunk):
        def repl(match):
            name = match.group(1)
            if name in keep:
                return match.group(0)
            return RAW + name

        return pattern.sub(repl, chunk)

    parts = GUID.split(text)
    out = []
    for index, part in enumerate(parts):
        if index % 2 == 1:
            out.append(part)
            continue
        out.append(sub(REL, sub(ABS, part)))
    return "".join(out)


def stage():
    keep = keep_files()
    if SITE.exists():
        shutil.rmtree(SITE)
    subprocess.check_call(
        [
            "rsync",
            "-a",
            "--exclude",
            ".git",
            "--exclude",
            "_site",
            "--exclude",
            "audio/*.mp3",
            "./",
            f"{SITE}/",
        ],
        cwd=ROOT,
    )
    audio_dir = SITE / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for name in sorted(keep):
        source = ROOT / "audio" / name
        if not source.is_file():
            raise SystemExit(f"missing audio file: {name}")
        shutil.copy2(source, audio_dir / name)
        copied += source.stat().st_size
    # Audio plus the rest of the site must stay under GitHub Pages' 1 GB limit.
    # 900MB left no room after EP 50; 950MB audio plus ~11MB of pages is still under 1 GB.
    if copied > 950_000_000:
        raise SystemExit(f"pages audio is {copied} bytes, over the 950MB guard")

    changed = 0
    for path in SITE.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        original = path.read_text(encoding="utf-8")
        updated = rewrite(original, keep)
        if updated != original:
            path.write_text(updated, encoding="utf-8")
            changed += 1
    print(f"kept {len(keep)} audio files, {copied} bytes; rewrote {changed} files")


if __name__ == "__main__":
    stage()
