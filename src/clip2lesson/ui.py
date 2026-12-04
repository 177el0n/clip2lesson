"""Local web UI built with Gradio. Runs on your machine; keys never leave it
except to call the provider you choose."""

from __future__ import annotations

import os
from pathlib import Path

from . import pipeline
from .lesson import LANGUAGE_NAMES
from .llm import PROVIDERS


def _open_folder_hint(path: Path) -> str:
    return f"Saved to: `{path}`\n\nOpen `index.html` in your browser (the video sits next to it)."


def launch(port: int = 7860, share: bool = False) -> None:
    try:
        import gradio as gr
    except ImportError as exc:
        raise SystemExit("Gradio is not installed. Run: pip install 'clip2lesson[ui]'") from exc

    def generate(source, provider, api_key, model, mode, lang, whisper_model, keep_video):
        logs: list[str] = []

        def progress(msg: str) -> None:
            logs.append(f"• {msg}")

        if not (source or "").strip():
            raise gr.Error("Enter a video URL or a local file path.")
        if mode == "video" and provider != "gemini":
            raise gr.Error("Video mode needs the Gemini provider.")
        try:
            html_path = pipeline.run(
                pipeline.Options(
                    source=source.strip(),
                    provider=provider,
                    api_key=api_key or None,
                    model=model or None,
                    mode=mode,
                    target_lang=lang,
                    whisper_model=whisper_model,
                    keep_video=keep_video,
                ),
                progress=progress,
            )
        except Exception as exc:
            logs.append(f"✗ {exc}")
            return "\n".join(logs), None, ""
        return "\n".join(logs), str(html_path), _open_folder_hint(html_path.parent)

    with gr.Blocks(title="clip2lesson") as demo:
        gr.Markdown(
            "# clip2lesson\nTurn a short video into an interactive study page. "
            "Use only for personal study and respect the platform's terms and the creator's rights."
        )
        with gr.Row():
            with gr.Column(scale=3):
                source = gr.Textbox(label="Video URL or local file", placeholder="https://x.com/.../status/...")
                with gr.Row():
                    provider = gr.Dropdown(list(PROVIDERS), value="gemini", label="LLM provider")
                    model = gr.Textbox(label="Model (optional)", placeholder="default")
                api_key = gr.Textbox(
                    label="API key (optional if set in .env)",
                    type="password",
                    value="",
                )
                with gr.Row():
                    mode = gr.Radio(
                        [("Local Whisper + LLM", "whisper"), ("Send video to Gemini", "video")],
                        value="whisper",
                        label="Mode",
                    )
                    lang = gr.Dropdown(
                        [(f"{name} ({code})", code) for code, name in LANGUAGE_NAMES.items()],
                        value=os.getenv("CLIP2LESSON_LANG", "ja"),
                        label="Lesson language",
                    )
                with gr.Accordion("Advanced", open=False):
                    whisper_model = gr.Dropdown(
                        ["tiny", "base", "small", "medium", "large-v3"],
                        value="small",
                        label="Whisper model (bigger = more accurate, slower)",
                    )
                    keep_video = gr.Checkbox(value=True, label="Copy the video next to the lesson (enables click-to-seek)")
                run_btn = gr.Button("Generate lesson", variant="primary")
            with gr.Column(scale=2):
                log = gr.Textbox(label="Progress", lines=12, interactive=False)
                file_out = gr.File(label="Lesson (index.html)")
                where = gr.Markdown()

        run_btn.click(
            generate,
            inputs=[source, provider, api_key, model, mode, lang, whisper_model, keep_video],
            outputs=[log, file_out, where],
        )

    demo.launch(server_name="127.0.0.1", server_port=port, share=share, inbrowser=True)
