"""Turn any uploaded video into a public MP4 Instagram can download."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx
from botocore.exceptions import ClientError

from core.cloudstorage.service.storageservice import StorageService

_ID = re.compile(r"^[0-9a-fA-F-]{36}$")
_MAX_BYTES = 150 * 1024 * 1024


def object_key(version_id: str) -> str:
    _check_id(version_id)
    return f"operations/publish-videos/{version_id}.mp4"


def public_url(version_id: str) -> str:
    base = os.getenv("PUBLIC_API_BASE", "https://api.viin.app").rstrip("/")
    return f"{base}/api/v1/marketing/videos/{version_id}.mp4"


def ensure_public_mp4(version_id: str, source_url: str) -> str:
    """Store an H.264 MP4 and return a link that answers both HEAD and GET."""
    key = object_key(version_id)
    source = (source_url or "").strip()
    if not source.startswith("https://"):
        raise ValueError("The video must be a public https URL")
    storage = StorageService()
    if _exists(storage, key):
        return public_url(version_id)
    if shutil.which("ffmpeg") is None:
        raise ValueError("Video conversion is not available on the server yet.")

    with tempfile.TemporaryDirectory(prefix="viin-video-") as folder:
        raw = Path(folder) / "source"
        mp4 = Path(folder) / "publish.mp4"
        _download(source, raw)
        _transcode(raw, mp4)
        with mp4.open("rb") as handle:
            storage.upload_file(
                handle,
                f"{version_id}.mp4",
                content_type="video/mp4",
                timeout_seconds=120,
                subfolder="operations/publish-videos/",
            )
    return public_url(version_id)


def video_head(version_id: str) -> tuple[int, dict[str, str]]:
    key = object_key(version_id)
    length = _length(StorageService(), key)
    if length is None:
        raise LookupError("Video not found")
    return 200, _headers(length)


def video_body(version_id: str, range_header: str | None):
    """Return status, headers, and a chunk iterator for the stored MP4."""
    key = object_key(version_id)
    storage = StorageService()
    length = _length(storage, key)
    if length is None:
        raise LookupError("Video not found")
    start, end = _range(range_header, length)
    status = 206 if range_header else 200
    headers = _headers(length)
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{length}"
        headers["Content-Length"] = str(end - start + 1)
    params = {"Bucket": storage.bucket, "Key": key}
    if status == 206:
        params["Range"] = f"bytes={start}-{end}"
    body = storage.s3_client.get_object(**params)["Body"]
    size = end - start + 1

    def chunks():
        remaining = size
        try:
            while remaining > 0:
                piece = body.read(min(256 * 1024, remaining))
                if not piece:
                    break
                remaining -= len(piece)
                yield piece
        finally:
            body.close()

    return status, headers, chunks()


def _check_id(version_id: str) -> None:
    if not _ID.match(version_id or ""):
        raise ValueError("Unknown video")


def _exists(storage: StorageService, key: str) -> bool:
    return _length(storage, key) is not None


def _length(storage: StorageService, key: str) -> int | None:
    try:
        found = storage.s3_client.head_object(Bucket=storage.bucket, Key=key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise
    return int(found["ContentLength"])


def _headers(length: int) -> dict[str, str]:
    return {
        "Content-Type": "video/mp4",
        "Content-Length": str(length),
        "Accept-Ranges": "bytes",
        "Cache-Control": "public, max-age=86400",
    }


def _range(header: str | None, length: int) -> tuple[int, int]:
    if not header:
        return 0, max(length - 1, 0)
    match = re.match(r"bytes=(\d*)-(\d*)$", header.strip())
    if match is None:
        raise ValueError("Unsupported range")
    start_raw, end_raw = match.group(1), match.group(2)
    if start_raw == "" and end_raw == "":
        raise ValueError("Unsupported range")
    if start_raw == "":
        suffix = int(end_raw)
        start = max(length - suffix, 0)
        end = length - 1
    else:
        start = int(start_raw)
        end = int(end_raw) if end_raw else length - 1
    if start >= length or start > end:
        raise ValueError("Range is outside the video")
    return start, min(end, length - 1)


def _download(url: str, dest: Path) -> None:
    try:
        with httpx.stream("GET", url, timeout=90, follow_redirects=True) as response:
            if response.status_code >= 400:
                raise ValueError("Viin could not download the video to prepare it for posting.")
            total = 0
            with dest.open("wb") as handle:
                for piece in response.iter_bytes():
                    total += len(piece)
                    if total > _MAX_BYTES:
                        raise ValueError("That video is larger than 150 MB.")
                    handle.write(piece)
    except httpx.HTTPError as exc:
        raise ValueError("Viin could not download the video to prepare it for posting.") from exc
    if dest.stat().st_size == 0:
        raise ValueError("The video file was empty.")


def _transcode(source: Path, dest: Path) -> None:
    has_audio = _has_audio(source)
    command = ["ffmpeg", "-y", "-i", str(source)]
    if not has_audio:
        command += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    command += [
        "-map", "0:v:0",
        "-map", "0:a:0?" if has_audio else "1:a:0",
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level", "4.0",
        "-pix_fmt", "yuv420p",
        "-preset", "veryfast",
        "-crf", "23",
        "-vf", "scale='min(1920,iw)':-2",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ac", "2",
        "-ar", "44100",
        "-movflags", "+faststart",
        "-shortest",
        str(dest),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=110, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Converting that video took too long.") from exc
    if result.returncode != 0 or not dest.exists() or dest.stat().st_size == 0:
        detail = (result.stderr or "").strip().splitlines()
        tail = detail[-1] if detail else "ffmpeg failed"
        raise ValueError(f"Could not convert this video to MP4. {tail[:240]}")


def _has_audio(source: Path) -> bool:
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(source),
        ],
        capture_output=True, text=True, timeout=20, check=False,
    )
    return probe.returncode == 0 and bool(probe.stdout.strip())
