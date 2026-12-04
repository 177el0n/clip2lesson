"""The lesson data format, the LLM prompt that produces it, and validation.

The LLM only produces JSON. All layout and interactivity live in the HTML
template, so every lesson looks and behaves the same no matter which model
generated it. See docs/lesson-schema.md for the full format.
"""

from __future__ import annotations

import json
import re
from typing import Any

LANGUAGE_NAMES = {
    "ja": "Japanese",
    "en": "English",
    "ko": "Korean",
    "zh": "Simplified Chinese",
    "zh-TW": "Traditional Chinese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "vi": "Vietnamese",
    "id": "Indonesian",
}

SCHEMA_DESCRIPTION = """{
  "title": "lesson title in TARGET language",
  "summary": "2-4 sentence overview in TARGET language",
  "level": "beginner | intermediate | advanced",
  "key_points": ["3-6 short takeaways in TARGET language"],
  "sections": [
    {
      "heading": "section heading in TARGET language",
      "start": 0,            // seconds where this part begins in the video
      "end": 75,             // seconds where it ends
      "explanation": "clear explanation in TARGET language; paragraphs separated by \\n\\n",
      "original": "the key source-language sentences from this part, verbatim"
    }
  ],
  "glossary": [
    {
      "term": "technical term exactly as written in the source language",
      "reading": "translation of the term in TARGET language",
      "definition": "one or two sentence definition in TARGET language"
    }
  ],
  "quiz": [
    {
      "question": "question in TARGET language",
      "choices": ["4 options in TARGET language"],
      "answer_index": 0,
      "explanation": "why the answer is correct, in TARGET language"
    }
  ]
}"""


def build_prompt(target_lang: str, transcript: str | None, title: str = "") -> str:
    """Prompt for turning a transcript (or an attached video) into lesson JSON."""
    lang = LANGUAGE_NAMES.get(target_lang, target_lang)
    source_block = (
        f"Here is the timestamped transcript of the video:\n\n<transcript>\n{transcript}\n</transcript>"
        if transcript
        else "The video is attached. Watch it, including any slides, code or diagrams on screen, "
        "and use their content as well as the speech."
    )
    title_line = f'The original post title or caption is: "{title}"\n' if title else ""
    return f"""You are an expert teacher who turns short technical videos into study material.
The learner's language (TARGET language) is {lang}.

{title_line}{source_block}

Write a lesson that helps the learner truly understand the video's content.

Rules:
- Do not translate line by line. Reorganise the content into 3-8 logical sections and
  explain it clearly, adding brief background where a learner would need it.
- Keep technical terms in their original form the first time they appear, with the
  {lang} translation in parentheses where natural, e.g. "注意機構 (attention)".
- Every important technical term used in the explanations must appear in the glossary
  (5-20 entries). The "term" field must match how the term is written in the explanations.
- "start"/"end" are seconds in the video and must be accurate.
- "original" contains short verbatim quotes from the source speech for that section.
- Write 3-6 multiple-choice quiz questions that test understanding, not trivia.
- Do not invent facts that are not supported by the video; if you add background,
  keep it general and well established.

Respond with JSON only, no markdown fences, matching this structure:
{SCHEMA_DESCRIPTION}
"""


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_json(text: str) -> dict[str, Any]:
    """Parse model output, tolerating markdown fences and leading/trailing chatter."""
    cleaned = _FENCE_RE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("The model did not return JSON.") from None
        return json.loads(cleaned[start : end + 1])


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return default


def normalize(data: dict[str, Any]) -> dict[str, Any]:
    """Validate and fill defaults so the template never breaks on model quirks."""
    if not isinstance(data, dict):
        raise ValueError("Lesson must be a JSON object.")

    sections = []
    for sec in data.get("sections") or []:
        if not isinstance(sec, dict) or not sec.get("explanation"):
            continue
        sections.append(
            {
                "heading": str(sec.get("heading") or "").strip() or "—",
                "start": _num(sec.get("start")),
                "end": _num(sec.get("end")),
                "explanation": str(sec["explanation"]).strip(),
                "original": str(sec.get("original") or "").strip(),
            }
        )
    if not sections:
        raise ValueError("Lesson has no sections.")

    glossary = []
    seen = set()
    for item in data.get("glossary") or []:
        if not isinstance(item, dict) or not item.get("term"):
            continue
        key = str(item["term"]).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        glossary.append(
            {
                "term": str(item["term"]).strip(),
                "reading": str(item.get("reading") or "").strip(),
                "definition": str(item.get("definition") or "").strip(),
            }
        )

    quiz = []
    for q in data.get("quiz") or []:
        if not isinstance(q, dict):
            continue
        choices = [str(c) for c in (q.get("choices") or []) if str(c).strip()]
        try:
            answer = int(q.get("answer_index", -1))
        except (TypeError, ValueError):
            answer = -1
        if len(choices) < 2 or not 0 <= answer < len(choices) or not q.get("question"):
            continue
        quiz.append(
            {
                "question": str(q["question"]).strip(),
                "choices": choices,
                "answer_index": answer,
                "explanation": str(q.get("explanation") or "").strip(),
            }
        )

    level = str(data.get("level") or "").lower()
    return {
        "title": str(data.get("title") or "").strip() or "Lesson",
        "summary": str(data.get("summary") or "").strip(),
        "level": level if level in {"beginner", "intermediate", "advanced"} else "",
        "key_points": [str(p).strip() for p in (data.get("key_points") or []) if str(p).strip()],
        "sections": sections,
        "glossary": glossary,
        "quiz": quiz,
    }
