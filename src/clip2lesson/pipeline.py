"""End-to-end pipeline: source -> video -> transcript -> lesson JSON -> HTML."""

from __future__ import annotations

import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import download, lesson, llm, render, transcribe

ProgressFn = Callable[[str], None]

MODES = ("whisper", "video")


@dataclass
class Options:
    source: str
    provider: str = "gemini"
    api_key: str | None = None
    model: str | None = None
    mode: str = "whisper"  # "whisper": local transcript -> any LLM; "video": send video to Gemini
    target_lang: str = "ja"
    whisper_model: str = "small"
    out_root: Path = Path("output")
    keep_video: bool = True


def _slug(text: str, fallback: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()[:40]
    return slug or fallback


def run(opts: Options, progress: ProgressFn | None = None) -> Path:
    say = progress or (lambda msg: None)
    if opts.mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")

    provider = llm.get_provider(opts.provider, opts.api_key, opts.model)
    if opts.mode == "video" and not provider.supports_video:
        raise ValueError(
            f"'{provider.name}' cannot watch video. Use mode 'whisper' or provider 'gemini'."
        )

    with tempfile.TemporaryDirectory(prefix="clip2lesson-") as tmp:
        say("Fetching video...")
        src = download.fetch(opts.source, Path(tmp))
        say(f"Got: {src.title or src.path.name}")

        transcript_text = None
        if opts.mode == "whisper":
            segments, detected = transcribe.transcribe(
                src.path, model_size=opts.whisper_model, progress=say
            )
            if not segments:
                raise RuntimeError("No speech was found in the video.")
            say(f"Transcribed {len(segments)} segments (language: {detected}).")
            transcript_text = transcribe.segments_to_text(segments)

        prompt = lesson.build_prompt(opts.target_lang, transcript_text, src.title)
        raw = provider.generate(
            prompt, video=src.path if opts.mode == "video" else None, progress=say
        )
        say("Validating lesson...")
        data = lesson.normalize(lesson.parse_json(raw))

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        out_dir = Path(opts.out_root) / f"{stamp}-{_slug(src.title, src.path.stem)}"
        out_dir.mkdir(parents=True, exist_ok=True)

        meta = {
            "source_url": src.source_url,
            "original_title": src.title,
            "uploader": src.uploader,
            "duration": src.duration,
            "model": f"{provider.name}/{provider.model}",
            "mode": opts.mode,
        }
        if transcript_text:
            (out_dir / "transcript.txt").write_text(transcript_text, encoding="utf-8")
        if opts.keep_video:
            video_name = "video" + (src.path.suffix or ".mp4")
            shutil.copy2(src.path, out_dir / video_name)
            meta["video_file"] = video_name

        html_path = render.write_lesson(data, meta, out_dir, opts.target_lang)

    say(f"Done: {html_path}")
    return html_path
