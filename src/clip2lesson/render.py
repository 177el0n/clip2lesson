"""Render lesson JSON into a single self-contained HTML page."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment, PackageLoader, select_autoescape

UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "summary": "Summary",
        "key_points": "Key points",
        "contents": "Contents",
        "lesson": "Lesson",
        "glossary": "Glossary",
        "quiz": "Quiz",
        "flashcards": "Flashcards",
        "show_original": "Show original",
        "hide_original": "Hide original",
        "understood": "Got it",
        "progress": "Progress",
        "check": "Check",
        "correct": "Correct!",
        "incorrect": "Not quite.",
        "score": "Score",
        "retry": "Try again",
        "flip": "Click the card to flip",
        "prev": "Prev",
        "next": "Next",
        "shuffle": "Shuffle",
        "source": "Source",
        "jump": "Jump to",
        "generated_with": "Generated with clip2lesson",
        "level_beginner": "Beginner",
        "level_intermediate": "Intermediate",
        "level_advanced": "Advanced",
    },
    "ja": {
        "summary": "概要",
        "key_points": "要点",
        "contents": "目次",
        "lesson": "解説",
        "glossary": "用語集",
        "quiz": "理解度クイズ",
        "flashcards": "フラッシュカード",
        "show_original": "原文を表示",
        "hide_original": "原文を隠す",
        "understood": "理解した",
        "progress": "進捗",
        "check": "答え合わせ",
        "correct": "正解！",
        "incorrect": "不正解",
        "score": "スコア",
        "retry": "もう一度",
        "flip": "カードをクリックで裏返す",
        "prev": "前へ",
        "next": "次へ",
        "shuffle": "シャッフル",
        "source": "元の動画",
        "jump": "この位置へ",
        "generated_with": "clip2lesson で生成",
        "level_beginner": "初級",
        "level_intermediate": "中級",
        "level_advanced": "上級",
    },
}

_env = Environment(
    loader=PackageLoader("clip2lesson", "templates"),
    autoescape=select_autoescape(["html", "j2"]),
)


def _safe_json(data: Any) -> str:
    """JSON that can be embedded in a <script> tag without breaking out of it."""
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def render_html(
    lesson: dict[str, Any],
    meta: dict[str, Any],
    target_lang: str = "ja",
) -> str:
    ui = {**UI_STRINGS["en"], **UI_STRINGS.get(target_lang.split("-")[0], {})}
    meta = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        **meta,
    }
    lesson_id = hashlib.sha1(
        (meta.get("source_url", "") + lesson.get("title", "")).encode("utf-8")
    ).hexdigest()[:12]
    payload = {"lesson": lesson, "meta": meta, "ui": ui, "id": lesson_id}
    template = _env.get_template("lesson.html.j2")
    return template.render(
        lang=target_lang,
        title=lesson.get("title", "Lesson"),
        payload_json=_safe_json(payload),
    )


def write_lesson(
    lesson: dict[str, Any],
    meta: dict[str, Any],
    out_dir: Path,
    target_lang: str = "ja",
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "lesson.json").write_text(
        json.dumps({"lesson": lesson, "meta": meta}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    html_path = out_dir / "index.html"
    html_path.write_text(render_html(lesson, meta, target_lang), encoding="utf-8")
    return html_path
