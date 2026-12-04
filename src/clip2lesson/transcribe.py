"""Local speech-to-text with faster-whisper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass
class Segment:
    start: float
    end: float
    text: str


def format_timestamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def segments_to_text(segments: list[Segment]) -> str:
    """Render segments as ``[mm:ss] text`` lines for the LLM prompt."""
    return "\n".join(f"[{format_timestamp(s.start)}] {s.text.strip()}" for s in segments)


def transcribe(
    video_path: Path,
    model_size: str = "small",
    language: str | None = None,
    progress: Callable[[str], None] | None = None,
) -> tuple[list[Segment], str]:
    """Transcribe ``video_path``. Returns (segments, detected_language)."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install 'clip2lesson[whisper]' "
            "or choose the Gemini video mode instead."
        ) from exc

    if progress:
        progress(f"Loading Whisper model '{model_size}' (first run downloads it)...")
    model = WhisperModel(model_size, device="auto", compute_type="default")
    raw_segments, info = model.transcribe(
        str(video_path), language=language, beam_size=5, vad_filter=True
    )
    segments: list[Segment] = []
    for seg in raw_segments:  # generator: transcription happens while iterating
        segments.append(Segment(start=seg.start, end=seg.end, text=seg.text))
        if progress and len(segments) % 20 == 0:
            progress(f"Transcribed up to {format_timestamp(seg.end)}...")
    return segments, info.language
