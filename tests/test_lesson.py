import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from clip2lesson import lesson, render  # noqa: E402
from clip2lesson.transcribe import Segment, format_timestamp, segments_to_text  # noqa: E402

SAMPLE = json.loads((ROOT / "examples" / "sample_lesson.json").read_text(encoding="utf-8"))


class ParseJsonTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(lesson.parse_json('{"a": 1}'), {"a": 1})

    def test_fenced(self):
        self.assertEqual(lesson.parse_json('```json\n{"a": 1}\n```'), {"a": 1})

    def test_chatter(self):
        self.assertEqual(lesson.parse_json('Sure! {"a": 1} Hope this helps.'), {"a": 1})

    def test_not_json(self):
        with self.assertRaises(ValueError):
            lesson.parse_json("no json here")


class NormalizeTests(unittest.TestCase):
    def test_sample_is_valid(self):
        data = lesson.normalize(SAMPLE["lesson"])
        self.assertEqual(len(data["sections"]), 4)
        self.assertEqual(len(data["quiz"]), 3)

    def test_drops_bad_items(self):
        data = lesson.normalize(
            {
                "sections": [{"heading": "x", "start": "12", "explanation": "ok"}, {"heading": "empty"}],
                "glossary": [{"term": "A"}, {"term": "a"}, {"nope": 1}],
                "quiz": [
                    {"question": "q", "choices": ["a", "b"], "answer_index": 5},
                    {"question": "q2", "choices": ["a", "b"], "answer_index": "1"},
                ],
                "level": "Expert",
            }
        )
        self.assertEqual(len(data["sections"]), 1)
        self.assertEqual(data["sections"][0]["start"], 12.0)
        self.assertEqual(len(data["glossary"]), 1)
        self.assertEqual([q["question"] for q in data["quiz"]], ["q2"])
        self.assertEqual(data["level"], "")

    def test_requires_sections(self):
        with self.assertRaises(ValueError):
            lesson.normalize({"title": "t"})


class PromptTests(unittest.TestCase):
    def test_transcript_prompt(self):
        p = lesson.build_prompt("ja", "[00:00] hello", "Title")
        self.assertIn("Japanese", p)
        self.assertIn("[00:00] hello", p)

    def test_video_prompt(self):
        self.assertIn("video is attached", lesson.build_prompt("en", None))


class RenderTests(unittest.TestCase):
    def test_render_escapes_script(self):
        data = lesson.normalize(SAMPLE["lesson"])
        data["title"] = "</script><script>alert(1)</script>"
        html = render.render_html(data, SAMPLE["meta"], "ja")
        self.assertEqual(html.count("</script>"), 2)  # data script + app script only
        self.assertIn('lang="ja"', html)

    def test_write(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = render.write_lesson(lesson.normalize(SAMPLE["lesson"]), SAMPLE["meta"], Path(tmp), "en")
            self.assertTrue(path.exists())
            self.assertTrue((Path(tmp) / "lesson.json").exists())


class TranscriptTests(unittest.TestCase):
    def test_timestamps(self):
        self.assertEqual(format_timestamp(75), "01:15")
        self.assertEqual(format_timestamp(3725), "1:02:05")
        self.assertEqual(segments_to_text([Segment(0, 1, " hi ")]), "[00:00] hi")


if __name__ == "__main__":
    unittest.main()
