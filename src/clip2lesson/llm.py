"""LLM providers. Each one takes a prompt (and optionally a video) and returns text.

To add a provider, implement ``generate`` and register it in ``PROVIDERS``.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable

ProgressFn = Callable[[str], None]


class Provider:
    name: str = ""
    env_key: str = ""
    default_model: str = ""
    model_env: str = ""
    supports_video: bool = False

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = (api_key or "").strip() or os.getenv(self.env_key, "")
        if not self.api_key:
            raise ValueError(
                f"No API key for {self.name}. Paste it in the UI or set {self.env_key}."
            )
        self.model = (model or "").strip() or os.getenv(self.model_env, "") or self.default_model

    def generate(
        self, prompt: str, video: Path | None = None, progress: ProgressFn | None = None
    ) -> str:
        raise NotImplementedError


class GeminiProvider(Provider):
    name = "gemini"
    env_key = "GEMINI_API_KEY"
    model_env = "CLIP2LESSON_GEMINI_MODEL"
    default_model = "gemini-flash-latest"
    supports_video = True

    def generate(self, prompt, video=None, progress=None):
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError("Run: pip install 'clip2lesson[gemini]'") from exc

        client = genai.Client(api_key=self.api_key)
        contents: list = []
        uploaded = None
        if video is not None:
            if progress:
                progress("Uploading video to Gemini...")
            uploaded = client.files.upload(file=str(video))
            # Videos are processed asynchronously; wait until they are ready.
            while uploaded.state and uploaded.state.name == "PROCESSING":
                time.sleep(3)
                uploaded = client.files.get(name=uploaded.name)
            if uploaded.state and uploaded.state.name == "FAILED":
                raise RuntimeError("Gemini could not process the video.")
            contents.append(uploaded)
        contents.append(prompt)

        if progress:
            progress(f"Generating lesson with {self.model}...")
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
        finally:
            if uploaded is not None:
                try:
                    client.files.delete(name=uploaded.name)
                except Exception:
                    pass
        return response.text or ""


class AnthropicProvider(Provider):
    name = "anthropic"
    env_key = "ANTHROPIC_API_KEY"
    model_env = "CLIP2LESSON_ANTHROPIC_MODEL"
    default_model = "claude-sonnet-5-5"

    def generate(self, prompt, video=None, progress=None):
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError("Run: pip install 'clip2lesson[anthropic]'") from exc
        if progress:
            progress(f"Generating lesson with {self.model}...")
        client = anthropic.Anthropic(api_key=self.api_key)
        message = client.messages.create(
            model=self.model,
            max_tokens=16000,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in message.content if block.type == "text")


class OpenAIProvider(Provider):
    name = "openai"
    env_key = "OPENAI_API_KEY"
    model_env = "CLIP2LESSON_OPENAI_MODEL"
    default_model = "gpt-5-mini"

    def generate(self, prompt, video=None, progress=None):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Run: pip install 'clip2lesson[openai]'") from exc
        if progress:
            progress(f"Generating lesson with {self.model}...")
        client = OpenAI(api_key=self.api_key)
        response = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or ""


PROVIDERS: dict[str, type[Provider]] = {
    p.name: p for p in (GeminiProvider, AnthropicProvider, OpenAIProvider)
}


def get_provider(name: str, api_key: str | None = None, model: str | None = None) -> Provider:
    try:
        cls = PROVIDERS[name]
    except KeyError:
        raise ValueError(f"Unknown provider '{name}'. Choose from: {', '.join(PROVIDERS)}")
    return cls(api_key=api_key, model=model)
