#!/usr/bin/env python3
"""Upload Kids World videos from videos/*.json + videos/*.mp4 to YouTube.

Uses only the Python standard library so it runs anywhere with zero installs.
Supports --dry-run (no credentials or network calls required).

Required environment variables for real uploads:
  YOUTUBE_CLIENT_ID
  YOUTUBE_CLIENT_SECRET
  YOUTUBE_REFRESH_TOKEN

Optional environment variables:
  YOUTUBE_PRIVACY_STATUS   unlisted (default), private, or public
  COUNTING_LONG_URL        URL to substitute for {LONG_URL} when links_to=counting-1-10
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEOS_DIR = ROOT / "videos"
STATE_FILE = ROOT / "published.json"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = (
    "https://www.googleapis.com/upload/youtube/v3/videos"
    "?uploadType=resumable&part=snippet,status"
)
CHUNK_SIZE = 4 * 1024 * 1024  # 4 MB


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_videos() -> list[tuple[dict, Path]]:
    items: list[tuple[dict, Path]] = []
    for json_path in sorted(VIDEOS_DIR.glob("*.json")):
        meta = json.loads(json_path.read_text(encoding="utf-8"))
        video_path = VIDEOS_DIR / meta["file"]
        if not video_path.is_file():
            raise FileNotFoundError(f"Missing video file for {json_path.name}: {video_path}")
        title = meta.get("title", "")
        if len(title) > 100:
            raise ValueError(f"Title exceeds 100 chars for {meta['slug']}: {len(title)}")
        items.append((meta, video_path))

    # Upload long videos before Shorts so {LONG_URL} can be resolved in the same run.
    items.sort(key=lambda pair: (0 if pair[0].get("kind") == "long" else 1, pair[0]["slug"]))
    return items


def resolve_description(meta: dict, state: dict) -> tuple[str, str | None]:
    desc: str = meta.get("description", "")
    links_to: str | None = meta.get("links_to")
    if "{LONG_URL}" not in desc:
        return desc, None

    target_url = None
    if links_to and links_to in state:
        target_url = state[links_to].get("url")
    elif links_to == "counting-1-10" and os.environ.get("COUNTING_LONG_URL", "").strip():
        target_url = os.environ["COUNTING_LONG_URL"].strip()

    if target_url:
        return desc.replace("{LONG_URL}", target_url), target_url

    # Clean fallback so a literal "{LONG_URL}" never leaks to YouTube.
    cleaned = desc.replace(": {LONG_URL}", "").replace("{LONG_URL}", "").strip()
    return cleaned, f"MISSING_LONG_URL({links_to})"


def refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    payload = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OAuth token refresh failed ({exc.code}): {body}") from exc
    return data["access_token"]


def upload_video(
    access_token: str,
    meta: dict,
    video_path: Path,
    description: str,
    privacy_status: str,
) -> dict:
    file_size = video_path.stat().st_size
    body = {
        "snippet": {
            "title": meta["title"],
            "description": description,
            "tags": meta.get("tags", []),
            "categoryId": str(meta.get("category", 27)),
            "defaultLanguage": "ar",
            "defaultAudioLanguage": "ar",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": bool(meta.get("made_for_kids", True)),
            "containsSyntheticMedia": bool(meta.get("synthetic_audio", False)),
        },
    }

    init_req = urllib.request.Request(
        UPLOAD_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(init_req, timeout=60) as resp:
            session_url = resp.headers.get("Location")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Upload init failed ({exc.code}): {err_body}") from exc

    if not session_url:
        raise RuntimeError("YouTube API did not return a resumable upload Location header.")

    with video_path.open("rb") as f:
        offset = 0
        while offset < file_size:
            chunk = f.read(CHUNK_SIZE)
            end = offset + len(chunk) - 1
            put_req = urllib.request.Request(
                session_url,
                data=chunk,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {offset}-{end}/{file_size}",
                    "Content-Type": "video/mp4",
                },
                method="PUT",
            )
            try:
                with urllib.request.urlopen(put_req, timeout=300) as resp:
                    if resp.status in (200, 201):
                        return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code == 308:
                    # Resume incomplete — continue with next chunk.
                    offset += len(chunk)
                    continue
                err_body = exc.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"Chunk upload failed ({exc.code}): {err_body}") from exc
            offset += len(chunk)

    raise RuntimeError("Upload finished sending bytes without receiving video metadata.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload Kids World videos to YouTube.")
    parser.add_argument("--dry-run", action="store_true", help="Validate metadata without uploading.")
    parser.add_argument("--force", action="store_true", help="Re-upload even if listed in published.json.")
    parser.add_argument(
        "--privacy",
        choices=("unlisted", "private", "public"),
        default=os.environ.get("YOUTUBE_PRIVACY_STATUS", "unlisted"),
        help="YouTube privacyStatus (default: unlisted).",
    )
    parser.add_argument("--slug", help="Upload only a single video slug.")
    args = parser.parse_args()

    state = load_state()
    videos = load_videos()
    if args.slug:
        videos = [pair for pair in videos if pair[0]["slug"] == args.slug]
        if not videos:
            print(f"No video found with slug '{args.slug}'.", file=sys.stderr)
            return 1

    pending = [
        (meta, path)
        for meta, path in videos
        if args.force or meta["slug"] not in state
    ]
    print(f"Found {len(videos)} video(s); {len(pending)} pending upload (privacy={args.privacy}).")

    if not pending:
        print("Nothing to upload.")
        return 0

    if args.dry_run:
        simulated_state = dict(state)
        for meta, path in pending:
            desc, link_note = resolve_description(meta, simulated_state)
            size_mb = path.stat().st_size / (1024 * 1024)
            print(
                f"[DRY-RUN] {meta['slug']} | kind={meta['kind']} | "
                f"file={path.name} ({size_mb:.2f} MB) | title_len={len(meta['title'])} | "
                f"desc_len={len(desc)} | tags={len(meta.get('tags', []))} | "
                f"link_status={link_note or 'ok'}"
            )
            if meta["kind"] == "long":
                simulated_state[meta["slug"]] = {"url": f"https://youtu.be/DRYRUN_{meta['slug']}"}
        return 0

    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        print(
            "Missing YouTube credentials. Set YOUTUBE_CLIENT_ID, "
            "YOUTUBE_CLIENT_SECRET, and YOUTUBE_REFRESH_TOKEN.",
            file=sys.stderr,
        )
        return 2

    access_token = refresh_access_token(client_id, client_secret, refresh_token)

    for meta, path in pending:
        slug = meta["slug"]
        desc, link_note = resolve_description(meta, state)
        if link_note and link_note.startswith("MISSING_LONG_URL"):
            print(f"Note: {slug} -> {link_note}; stripping placeholder from description.")
        print(f"Uploading {slug} ({path.name})...")
        result = upload_video(access_token, meta, path, desc, args.privacy)
        video_id = result["id"]
        url = f"https://youtu.be/{video_id}"
        state[slug] = {
            "video_id": video_id,
            "url": url,
            "title": meta["title"],
            "privacy_status": args.privacy,
            "uploaded_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        save_state(state)
        print(f"Uploaded {slug} -> {url}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
