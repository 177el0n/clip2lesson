"""Fetch a video from a URL (via yt-dlp) or accept a local file."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SourceVideo:
    path: Path
    title: str = ""
    uploader: str = ""
    duration: float | None = None
    source_url: str = ""
    extra: dict = field(default_factory=dict)


def is_url(value: str) -> bool:
    return value.startswith(("http://", "https://"))


def fetch(source: str, workdir: Path) -> SourceVideo:
    """Return a local video file for ``source`` (a URL or a path)."""
    if not is_url(source):
        path = Path(source).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Video file not found: {path}")
        return SourceVideo(path=path, title=path.stem)

    try:
        from yt_dlp import YoutubeDL
    except ImportError as exc:  # pragma: no cover - dependency is required
        raise RuntimeError("yt-dlp is not installed. Run: pip install yt-dlp") from exc

    workdir.mkdir(parents=True, exist_ok=True)
    has_ffmpeg = shutil.which("ffmpeg") is not None
    opts = {
        "outtmpl": str(workdir / "%(id)s.%(ext)s"),
        # Without ffmpeg we cannot merge separate audio/video streams,
        # so ask for a single progressive file.
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b" if has_ffmpeg else "b[ext=mp4]/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(source, download=True)
        if info.get("_type") == "playlist" and info.get("entries"):
            # An X post can contain several videos; use the first one.
            info = info["entries"][0]
        path = Path(ydl.prepare_filename(info))
        if not path.exists():
            merged = path.with_suffix(".mp4")
            if merged.exists():
                path = merged
    if not path.exists():
        raise RuntimeError(f"Download finished but the file was not found: {path}")

    return SourceVideo(
        path=path,
        title=info.get("title") or info.get("description", "")[:80] or path.stem,
        uploader=info.get("uploader") or info.get("channel") or "",
        duration=info.get("duration"),
        source_url=info.get("webpage_url") or source,
        extra={"extractor": info.get("extractor_key", "")},
    )
