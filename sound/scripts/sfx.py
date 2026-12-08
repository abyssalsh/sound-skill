#!/usr/bin/env python3
"""Find and download CC0 sound effects from Freesound."""
import argparse
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.error import URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

USER_AGENT = "Mozilla/5.0 sound-skill"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"


def cache_path(sound_id):
    cache_root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return cache_root / "sound-skill" / f"{sound_id}.json"


def put_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        temp_path.write_bytes(data)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def preview_matches(url, sound_id):
    parsed = urlsplit(url)
    path_pattern = rf"/previews/[0-9]+/{sound_id}_[0-9]+-[hl]q\.mp3"
    return (
        parsed.scheme == "https"
        and parsed.netloc == "cdn.freesound.org"
        and re.fullmatch(path_pattern, parsed.path)
    )


def read_search_page(query, page):
    params = {"q": query, "s": "Automatic by relevance", "page": page,
              "f": 'license:"Creative Commons 0"'}
    request = Request("https://freesound.org/search/?" + urlencode(params),
                      headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=12) as response:
        markup = response.read().decode("utf-8")
    if not re.search(r'<[^>]+\bname="q"', markup) and 'class="bw-search__result"' not in markup:
        raise ValueError("Freesound returned an unexpected search page")
    for block in markup.split('class="bw-search__result"')[1:]:
        license_match = re.search(r'title="License: ([^"]+)"', block)
        if not license_match or license_match.group(1) != "Creative Commons 0":
            continue
        fields = {}
        for name, value in re.findall(r'\bdata-([\w-]+)="([^"]*)"', block):
            fields.setdefault(name, html.unescape(value))
        sound_id = fields.get("sound-id", "")
        author = fields.get("username")
        preview = fields.get("mp3", "")
        if not re.fullmatch(r"[0-9]+", sound_id) or not author or not preview_matches(preview, sound_id):
            continue
        try:
            seconds = float(fields.get("duration", ""))
        except ValueError:
            continue
        if not math.isfinite(seconds) or seconds <= 0:
            continue
        description = re.search(r'<div class="max-h-60px[^"]*"\s*>\s*(.*?)\s*</div>', block, re.S)
        description_text = re.sub(r"<[^>]+>", " ", description.group(1)) if description else ""
        yield {
            "id": sound_id,
            "title": fields.get("title") or sound_id,
            "author": author,
            "seconds": seconds,
            "description": " ".join(html.unescape(description_text).split())[:240],
            "license": "CC0",
            "license_url": LICENSE_URL,
            "source_url": f"https://freesound.org/people/{quote(author, safe='')}/sounds/{sound_id}/",
            "preview_url": preview.removesuffix("-lq.mp3") + "-hq.mp3"
                           if preview.endswith("-lq.mp3") else preview,
        }


def search(args):
    if not 1 <= args.limit <= 30 or not 1 <= args.pages <= 3:
        raise ValueError("Use --limit 1–30 and --pages 1–3")
    if args.max_seconds is not None and (not math.isfinite(args.max_seconds) or args.max_seconds <= 0):
        raise ValueError("--max-seconds must be a positive number")
    results = {}
    for page in range(1, args.pages + 1):
        for sound in read_search_page(args.query, page):
            if args.max_seconds is None or sound["seconds"] <= args.max_seconds:
                results.setdefault(sound["id"], sound)
        if len(results) >= args.limit:
            break
    selected = list(results.values())[:args.limit]
    for sound in selected:
        put_file(cache_path(sound["id"]), json_bytes(sound))
    print(json_bytes(selected).decode().rstrip())


def get_sound(output, sound_id):
    if not re.fullmatch(r"[0-9]+", sound_id):
        raise ValueError("Expected a numeric Freesound ID")
    try:
        sound = json.loads(cache_path(sound_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError("Search for this ID first") from None
    preview = sound.get("preview_url", "")
    if sound.get("license") != "CC0" or not preview_matches(preview, sound_id):
        raise ValueError("No verified CC0 MP3 preview")
    audio = output / f"freesound-{sound_id}.mp3"
    record_path = audio.with_suffix(".json")
    if audio.is_file() and record_path.is_file():
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if record.get("preview_url") == preview and record.get("sha256") == hashlib.sha256(audio.read_bytes()).hexdigest():
            return audio, record_path
    request = Request(preview, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=20) as response:
        if not preview_matches(response.geturl(), sound_id):
            raise ValueError("Unexpected preview URL")
        data = response.read()
    has_frame_sync = len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0
    if len(data) < 128 or not (data.startswith(b"ID3") or has_frame_sync):
        raise ValueError("Downloaded preview is not MP3 audio")
    if audio.exists() and audio.read_bytes() != data:
        raise ValueError(f"Existing file differs from the preview: {audio}")
    if not audio.exists():
        put_file(audio, data)
    record = {**sound, "filename": audio.name, "format": "Freesound MP3 preview",
              "sha256": hashlib.sha256(data).hexdigest()}
    put_file(record_path, json_bytes(record))
    return audio, record_path


def get(args):
    files = []
    failed = False
    for sound_id in dict.fromkeys(args.ids):
        try:
            audio, record = get_sound(args.output.resolve(), sound_id)
            files.append({"id": sound_id, "audio": str(audio), "provenance": str(record)})
        except (OSError, ValueError, URLError) as error:
            files.append({"id": sound_id, "error": str(error)})
            failed = True
    print(json_bytes(files).decode().rstrip())
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    find = actions.add_parser("search", help="Search the public Freesound site for CC0 previews")
    find.add_argument("query")
    find.add_argument("--limit", type=int, default=5)
    find.add_argument("--pages", type=int, default=1)
    find.add_argument("--max-seconds", type=float)
    save = actions.add_parser("get", help="Download previously found sound IDs")
    save.add_argument("output", type=Path)
    save.add_argument("ids", nargs="+")
    args = parser.parse_args()
    try:
        return search(args) if args.action == "search" else get(args)
    except (OSError, ValueError, URLError) as error:
        parser.exit(1, f"sound: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
