# Lesson JSON schema

The LLM returns one JSON object. `lesson.normalize()` validates it, drops malformed items and fills in defaults before rendering, so the template never breaks on model quirks.

```jsonc
{
  "title": "Lesson title (target language)",
  "summary": "2-4 sentence overview",
  "level": "beginner | intermediate | advanced",
  "key_points": ["short takeaway", "..."],
  "sections": [
    {
      "heading": "Section heading",
      "start": 0,          // seconds into the video
      "end": 75,
      "explanation": "Paragraphs separated by \n\n. Supports `code` and **bold**.",
      "original": "Verbatim quotes from the source speech"
    }
  ],
  "glossary": [
    {
      "term": "attention",          // as written in the explanations; used for tooltips
      "reading": "注意機構",          // translation in the target language
      "definition": "Short definition"
    }
  ],
  "quiz": [
    {
      "question": "Question",
      "choices": ["A", "B", "C", "D"],
      "answer_index": 0,
      "explanation": "Why the answer is correct"
    }
  ]
}
```

## Saved file

`lesson.json` in each output folder wraps the lesson with metadata:

```jsonc
{
  "lesson": { /* the object above */ },
  "meta": {
    "source_url": "https://x.com/...",
    "original_title": "Caption of the original post",
    "uploader": "handle",
    "duration": 185,
    "model": "gemini/gemini-flash-latest",
    "mode": "whisper",
    "video_file": "video.mp4"   // present when the video was copied next to the page
  }
}
```

You can edit `lesson.json` by hand and rebuild the page with `clip2lesson render path/to/lesson.json`.

## Rules for validation

| Field | Rule |
|---|---|
| `sections` | Items without `explanation` are dropped. At least one section is required. |
| `start` / `end` | Coerced to non-negative numbers. |
| `glossary` | Items without `term` are dropped; duplicate terms (case-insensitive) are removed. |
| `quiz` | Items need a question, at least two choices and a valid `answer_index`. |
| `level` | Anything other than the three values becomes empty. |
