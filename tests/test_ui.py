import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from clip2lesson import lesson, pipeline, render, ui  # noqa: E402

SAMPLE = json.loads((ROOT / "examples" / "sample_lesson.json").read_text(encoding="utf-8"))


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        folder = cls.out / "20260101-000000-sample"
        render.write_lesson(lesson.normalize(SAMPLE["lesson"]), {**SAMPLE["meta"], "video_file": "video.mp4"}, folder)
        (folder / "video.mp4").write_bytes(bytes(range(256)) * 4)

        def fake_run(opts, progress=None):
            progress("step one")
            if opts.source == "fail":
                raise RuntimeError("boom")
            return folder / "index.html"

        cls._orig_run = pipeline.run
        pipeline.run = fake_run

        cls.app = ui.App(cls.out)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        cls.port = cls.server.server_address[1]
        cls.server.RequestHandlerClass = ui.make_handler(cls.app, cls.port)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        pipeline.run = cls._orig_run
        cls.tmp.cleanup()

    def req(self, path, data=None, headers=None, method=None):
        r = urllib.request.Request(self.base + path, data=data, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def run_job(self, source):
        status, body, _ = self.req(
            "/api/run", json.dumps({"source": source}).encode(), {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 202)
        job_id = json.loads(body)["id"]
        for _ in range(50):
            job = json.loads(self.req(f"/api/jobs/{job_id}")[1])
            if job["status"] != "running":
                return job
            time.sleep(0.05)
        self.fail("job did not finish")

    def test_page_and_config(self):
        self.assertEqual(self.req("/")[0], 200)
        cfg = json.loads(self.req("/api/config")[1])
        self.assertEqual({p["name"] for p in cfg["providers"]}, {"gemini", "anthropic", "openai"})

    def test_lessons_list_and_files(self):
        items = json.loads(self.req("/api/lessons")[1])
        self.assertEqual(items[0]["folder"], "20260101-000000-sample")
        status, body, _ = self.req("/lessons/20260101-000000-sample/")
        self.assertEqual(status, 200)
        self.assertIn(b"lesson-data", body)

    def test_redirect_without_slash(self):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None

        opener = urllib.request.build_opener(NoRedirect)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            opener.open(self.base + "/lessons/20260101-000000-sample")
        self.assertEqual(cm.exception.code, 301)

    def test_video_range(self):
        status, body, headers = self.req("/lessons/20260101-000000-sample/video.mp4", headers={"Range": "bytes=10-19"})
        self.assertEqual(status, 206)
        self.assertEqual(body, bytes(range(10, 20)))
        self.assertEqual(headers["Content-Range"], "bytes 10-19/1024")

    def test_path_traversal_blocked(self):
        self.assertEqual(self.req("/lessons/../../etc/passwd")[0], 404)
        self.assertEqual(self.req("/lessons/%2e%2e/%2e%2e/etc/passwd")[0], 404)

    def test_bad_host_blocked(self):
        self.assertEqual(self.req("/api/config", headers={"Host": "evil.example"})[0], 403)

    def test_cross_origin_post_blocked(self):
        status = self.req(
            "/api/run", b"{}", {"Content-Type": "application/json", "Origin": "https://evil.example"}
        )[0]
        self.assertEqual(status, 403)
        self.assertEqual(self.req("/api/run", b"source=x", {"Content-Type": "text/plain"})[0], 415)

    def test_job_success_and_error(self):
        ok = self.run_job("https://x.com/a/status/1")
        self.assertEqual(ok["status"], "done")
        self.assertEqual(ok["result"], "20260101-000000-sample")
        self.assertEqual(ok["logs"], ["step one"])
        bad = self.run_job("fail")
        self.assertEqual(bad["status"], "error")
        self.assertEqual(bad["error"], "boom")


if __name__ == "__main__":
    unittest.main()
