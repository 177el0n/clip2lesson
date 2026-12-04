"""Command-line interface.

    clip2lesson https://x.com/user/status/123            # generate a lesson
    clip2lesson ui                                       # open the web UI
    clip2lesson render output/.../lesson.json            # re-render saved JSON
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__


def _load_env() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass


def _cmd_ui(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="clip2lesson ui")
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("-o", "--out", type=Path, default=Path("output"), help="Where lessons are saved")
    parser.add_argument("--no-browser", action="store_true", help="Do not open the browser automatically")
    args = parser.parse_args(argv)
    from .ui import launch

    try:
        launch(port=args.port, out_root=args.out, open_browser=not args.no_browser)
    except OSError as exc:
        print(f"Error: could not start the UI on port {args.port} ({exc}). Try --port 7861.", file=sys.stderr)
        return 1
    return 0


def _cmd_render(argv: list[str]) -> int:
    from . import lesson, render

    parser = argparse.ArgumentParser(prog="clip2lesson render", description="Re-render a saved lesson.json")
    parser.add_argument("json_path", type=Path)
    parser.add_argument("--lang", default="ja")
    parser.add_argument("--out", type=Path, help="Output folder (default: same folder as the JSON)")
    args = parser.parse_args(argv)
    payload = json.loads(args.json_path.read_text(encoding="utf-8"))
    data = lesson.normalize(payload.get("lesson", payload))
    meta = payload.get("meta", {})
    path = render.write_lesson(data, meta, args.out or args.json_path.parent, args.lang)
    print(path)
    return 0


def _cmd_run(argv: list[str]) -> int:
    from . import pipeline
    from .llm import PROVIDERS

    parser = argparse.ArgumentParser(
        prog="clip2lesson",
        description="Turn a video into an interactive study page.",
        epilog="Other commands: 'clip2lesson ui' (web UI), 'clip2lesson render <lesson.json>'.",
    )
    parser.add_argument("source", help="Video URL (X, YouTube, ...) or a local video file")
    parser.add_argument("-p", "--provider", choices=list(PROVIDERS), default="gemini")
    parser.add_argument("-m", "--model", help="Model name (default depends on provider)")
    parser.add_argument("--api-key", help="API key (default: read from environment / .env)")
    parser.add_argument(
        "--mode",
        choices=pipeline.MODES,
        default="whisper",
        help="whisper: transcribe locally, then send text to the LLM. "
        "video: send the video itself to Gemini (no local transcription).",
    )
    parser.add_argument("-l", "--lang", default="ja", help="Lesson language code (default: ja)")
    parser.add_argument("--whisper-model", default="small", help="tiny, base, small, medium, large-v3 ...")
    parser.add_argument("-o", "--out", type=Path, default=Path("output"))
    parser.add_argument("--no-video", action="store_true", help="Do not copy the video next to the lesson")
    parser.add_argument("--version", action="version", version=f"clip2lesson {__version__}")
    args = parser.parse_args(argv)

    opts = pipeline.Options(
        source=args.source,
        provider=args.provider,
        api_key=args.api_key,
        model=args.model,
        mode=args.mode,
        target_lang=args.lang,
        whisper_model=args.whisper_model,
        out_root=args.out,
        keep_video=not args.no_video,
    )
    try:
        path = pipeline.run(opts, progress=lambda m: print(f"• {m}", file=sys.stderr))
    except Exception as exc:  # show a friendly message instead of a traceback
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(path)
    return 0


def main(argv: list[str] | None = None) -> int:
    _load_env()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "ui":
        return _cmd_ui(argv[1:])
    if argv and argv[0] == "render":
        return _cmd_render(argv[1:])
    return _cmd_run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
