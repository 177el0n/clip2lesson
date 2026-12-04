"""Local web UI built only on the Python standard library.

Runs on 127.0.0.1, so API keys and videos stay on your machine except for the
call to the LLM provider you choose. No web framework is needed, which keeps
installation light and avoids dependency conflicts.
"""

from __future__ import annotations

import json
import mimetypes
import os
import threading
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import __version__, pipeline
from .lesson import LANGUAGE_NAMES
from .llm import PROVIDERS

MAX_BODY = 64 * 1024


class Job:
    def __init__(self) -> None:
        self.id = uuid.uuid4().hex[:12]
        self.status = "running"  # running | done | error
        self.logs: list[str] = []
        self.result: str | None = None  # lesson folder name inside the output root
        self.error: str | None = None
        self.lock = threading.Lock()

    def log(self, msg: str) -> None:
        with self.lock:
            self.logs.append(msg)

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "id": self.id,
                "status": self.status,
                "logs": list(self.logs),
                "result": self.result,
                "error": self.error,
            }


class App:
    def __init__(self, out_root: Path) -> None:
        self.out_root = out_root.resolve()
        self.jobs: dict[str, Job] = {}

    def start_job(self, params: dict) -> Job:
        job = Job()
        self.jobs[job.id] = job

        def work() -> None:
            try:
                opts = pipeline.Options(
                    source=str(params.get("source") or "").strip(),
                    provider=str(params.get("provider") or "gemini"),
                    api_key=str(params.get("api_key") or "") or None,
                    model=str(params.get("model") or "") or None,
                    mode=str(params.get("mode") or "whisper"),
                    target_lang=str(params.get("lang") or "ja"),
                    whisper_model=str(params.get("whisper_model") or "small"),
                    out_root=self.out_root,
                    keep_video=bool(params.get("keep_video", True)),
                )
                if not opts.source:
                    raise ValueError("Enter a video URL or a local file path.")
                html_path = pipeline.run(opts, progress=job.log)
                with job.lock:
                    job.result = html_path.parent.name
                    job.status = "done"
            except Exception as exc:  # report any failure to the page
                with job.lock:
                    job.error = str(exc) or exc.__class__.__name__
                    job.status = "error"

        threading.Thread(target=work, daemon=True).start()
        return job

    def list_lessons(self) -> list[dict]:
        items = []
        if self.out_root.is_dir():
            for folder in sorted(self.out_root.iterdir(), reverse=True):
                data_file = folder / "lesson.json"
                if not (folder / "index.html").is_file() or not data_file.is_file():
                    continue
                try:
                    data = json.loads(data_file.read_text(encoding="utf-8"))
                    title = data.get("lesson", {}).get("title") or folder.name
                except (OSError, ValueError):
                    title = folder.name
                items.append({"folder": folder.name, "title": title})
        return items[:50]


def make_handler(app: App, port: int):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = f"clip2lesson/{__version__}"

        def log_message(self, fmt, *args):  # keep the terminal quiet
            pass

        # --- helpers ---
        def _host_ok(self) -> bool:
            # Blocks DNS-rebinding: only answer requests addressed to localhost.
            return self.headers.get("Host", "") in allowed_hosts

        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, data, status: int = 200) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _serve_lesson_file(self, rel: str) -> None:
            target = (app.out_root / rel).resolve()
            if app.out_root not in target.parents or not target.is_file():
                self._json({"error": "not found"}, 404)
                return
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            size = target.stat().st_size
            rng = self.headers.get("Range", "")
            # Range support so the browser can seek inside the video.
            if rng.startswith("bytes="):
                try:
                    start_s, end_s = rng[6:].split("-", 1)
                    start = int(start_s) if start_s else max(0, size - int(end_s))
                    end = min(int(end_s), size - 1) if end_s and start_s else size - 1
                except ValueError:
                    start, end = 0, size - 1
                if start >= size or start > end:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                length = end - start + 1
                self.send_response(HTTPStatus.PARTIAL_CONTENT)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                with target.open("rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = f.read(min(1024 * 1024, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            if self.command == "HEAD":
                return
            with target.open("rb") as f:
                while chunk := f.read(1024 * 1024):
                    self.wfile.write(chunk)

        # --- routes ---
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if not self._host_ok():
                self._json({"error": "forbidden"}, 403)
                return
            path = urlparse(self.path).path
            try:
                if path == "/":
                    self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                elif path == "/api/config":
                    self._json(
                        {
                            "version": __version__,
                            "providers": [
                                {
                                    "name": name,
                                    "default_model": cls.default_model,
                                    "has_key": bool(os.getenv(cls.env_key)),
                                    "supports_video": cls.supports_video,
                                }
                                for name, cls in PROVIDERS.items()
                            ],
                            "languages": [{"code": c, "name": n} for c, n in LANGUAGE_NAMES.items()],
                            "default_lang": os.getenv("CLIP2LESSON_LANG", "ja"),
                            "output": str(app.out_root),
                        }
                    )
                elif path == "/api/lessons":
                    self._json(app.list_lessons())
                elif path.startswith("/api/jobs/"):
                    job = app.jobs.get(path.rsplit("/", 1)[-1])
                    self._json(job.snapshot() if job else {"error": "unknown job"}, 200 if job else 404)
                elif path.startswith("/lessons/"):
                    rel = unquote(path[len("/lessons/"):])
                    if "/" not in rel:
                        # Folder without trailing slash: redirect so relative links (video.mp4) work.
                        self.send_response(HTTPStatus.MOVED_PERMANENTLY)
                        self.send_header("Location", path + "/")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    if rel.endswith("/"):
                        rel += "index.html"
                    self._serve_lesson_file(rel)
                else:
                    self._json({"error": "not found"}, 404)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            if not self._host_ok():
                self._json({"error": "forbidden"}, 403)
                return
            # Only accept JSON from our own page (blocks cross-site form posts).
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc not in allowed_hosts:
                self._json({"error": "forbidden"}, 403)
                return
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                self._json({"error": "expected JSON"}, 415)
                return
            if urlparse(self.path).path != "/api/run":
                self._json({"error": "not found"}, 404)
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._json({"error": "request too large"}, 413)
                return
            try:
                params = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                self._json({"error": "invalid JSON"}, 400)
                return
            job = app.start_job(params if isinstance(params, dict) else {})
            self._json({"id": job.id}, 202)

    return Handler


def launch(port: int = 7860, out_root: Path = Path("output"), open_browser: bool = True) -> None:
    app = App(out_root)
    app.out_root.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, port))
    url = f"http://127.0.0.1:{port}/"
    print(f"clip2lesson UI running at {url}  (Ctrl+C to stop)")
    print(f"Lessons are saved in: {app.out_root}")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>clip2lesson</title>
<style>
:root { --bg:#f7f7f5; --surface:#fff; --text:#1f2328; --muted:#656d76; --border:#e3e3e0; --accent:#2f6fde; --accent-soft:#e8f0fd; --ok:#1a7f37; --ng:#c62828;
  --font: system-ui, -apple-system, "Segoe UI", "Hiragino Sans", "Noto Sans JP", sans-serif; --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
@media (prefers-color-scheme: dark) { :root { --bg:#111315; --surface:#1a1d21; --text:#e6e6e3; --muted:#9aa0a6; --border:#2c3036; --accent:#6ea1ff; --accent-soft:#1d2a42; --ok:#4cc26a; --ng:#ff6b6b; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text); font-family:var(--font); line-height:1.6; }
.wrap { max-width:1080px; margin:0 auto; padding:28px 20px 60px; }
h1 { margin:0; font-size:1.6rem; } .sub { color:var(--muted); margin:4px 0 24px; font-size:.92rem; }
.grid { display:grid; grid-template-columns:minmax(0,3fr) minmax(0,2fr); gap:20px; align-items:start; }
@media (max-width:860px) { .grid { grid-template-columns:1fr; } }
.card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:20px; }
.card h2 { font-size:1rem; margin:0 0 12px; }
label { display:block; font-size:.85rem; font-weight:600; margin:14px 0 6px; } label:first-child { margin-top:0; }
.hint { font-weight:400; color:var(--muted); }
input[type=text], input[type=password], select { width:100%; padding:9px 12px; border:1px solid var(--border); border-radius:8px; background:var(--bg); color:var(--text); font:inherit; }
.row { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.seg { display:flex; gap:8px; flex-wrap:wrap; } .seg label { margin:0; font-weight:400; display:flex; gap:6px; align-items:center; border:1px solid var(--border); border-radius:8px; padding:7px 12px; cursor:pointer; }
.seg input { accent-color:var(--accent); }
details { margin-top:14px; } summary { cursor:pointer; color:var(--muted); font-size:.88rem; }
.check { display:flex; gap:8px; align-items:center; font-weight:400; }
button.primary { margin-top:18px; width:100%; padding:11px; border:0; border-radius:8px; background:var(--accent); color:#fff; font:inherit; font-weight:600; cursor:pointer; }
button.primary:disabled { opacity:.6; cursor:wait; }
#log { font-family:var(--mono); font-size:.82rem; background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:10px 12px; min-height:180px; max-height:320px; overflow:auto; white-space:pre-wrap; margin:0; }
.status { margin-top:10px; font-size:.92rem; } .status.ok { color:var(--ok); } .status.ng { color:var(--ng); }
.status a { font-weight:600; }
ul.lessons { list-style:none; margin:0; padding:0; } ul.lessons li { border-bottom:1px solid var(--border); } ul.lessons li:last-child { border:0; }
ul.lessons a { display:block; padding:9px 4px; text-decoration:none; color:var(--text); } ul.lessons a:hover { color:var(--accent); }
ul.lessons small { color:var(--muted); font-family:var(--mono); font-size:.75rem; display:block; }
.empty { color:var(--muted); font-size:.9rem; }
.note { color:var(--muted); font-size:.8rem; margin-top:14px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>clip2lesson</h1>
  <p class="sub">Turn a short video into an interactive study page. For personal study only; respect the platform's terms and the creator's rights.</p>
  <div class="grid">
    <form class="card" id="form" autocomplete="off">
      <label for="source">Video URL or local file path</label>
      <input type="text" id="source" placeholder="https://x.com/.../status/..." required>
      <div class="row">
        <div><label for="provider">LLM provider</label><select id="provider"></select></div>
        <div><label for="model">Model <span class="hint">(optional)</span></label><input type="text" id="model"></div>
      </div>
      <label for="api_key">API key <span class="hint" id="key-hint"></span></label>
      <input type="password" id="api_key" placeholder="Paste your key (sent only to this local app)">
      <label>Mode</label>
      <div class="seg">
        <label><input type="radio" name="mode" value="whisper" checked> Local Whisper + LLM</label>
        <label><input type="radio" name="mode" value="video"> Send video to Gemini</label>
      </div>
      <label for="lang">Lesson language</label>
      <select id="lang"></select>
      <details>
        <summary>Advanced</summary>
        <label for="whisper_model">Whisper model <span class="hint">(bigger = more accurate, slower)</span></label>
        <select id="whisper_model"><option>tiny</option><option>base</option><option selected>small</option><option>medium</option><option>large-v3</option></select>
        <label class="check"><input type="checkbox" id="keep_video" checked> Copy the video next to the lesson (enables click-to-seek)</label>
      </details>
      <button class="primary" id="run" type="submit">Generate lesson</button>
      <p class="note" id="out-note"></p>
    </form>
    <div style="display:flex;flex-direction:column;gap:20px">
      <div class="card"><h2>Progress</h2><pre id="log">Waiting...</pre><div class="status" id="status"></div></div>
      <div class="card"><h2>Your lessons</h2><ul class="lessons" id="lessons"></ul></div>
    </div>
  </div>
</div>
<script>
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var cfg = null;
  function opt(sel, value, label) { var o = document.createElement("option"); o.value = value; o.textContent = label; sel.appendChild(o); }
  function mode() { return document.querySelector("input[name=mode]:checked").value; }
  function provider() { return cfg.providers.filter(function (p) { return p.name === $("provider").value; })[0]; }
  function syncProvider() {
    var p = provider();
    $("model").placeholder = p.default_model;
    $("key-hint").textContent = p.has_key ? "(found in .env; leave blank to use it)" : "(required)";
    var videoRadio = document.querySelector("input[value=video]");
    videoRadio.disabled = !p.supports_video;
    if (!p.supports_video && mode() === "video") document.querySelector("input[value=whisper]").checked = true;
  }
  function loadLessons() {
    fetch("/api/lessons").then(function (r) { return r.json(); }).then(function (items) {
      var ul = $("lessons"); ul.innerHTML = "";
      if (!items.length) { var li = document.createElement("li"); li.className = "empty"; li.textContent = "No lessons yet."; ul.appendChild(li); return; }
      items.forEach(function (it) {
        var li = document.createElement("li"), a = document.createElement("a"), s = document.createElement("small");
        a.href = "/lessons/" + encodeURIComponent(it.folder) + "/"; a.target = "_blank"; a.rel = "noopener";
        a.textContent = it.title; s.textContent = it.folder; a.appendChild(s); li.appendChild(a); ul.appendChild(li);
      });
    });
  }
  fetch("/api/config").then(function (r) { return r.json(); }).then(function (c) {
    cfg = c;
    c.providers.forEach(function (p) { opt($("provider"), p.name, p.name); });
    c.languages.forEach(function (l) { opt($("lang"), l.code, l.name + " (" + l.code + ")"); });
    $("lang").value = c.default_lang;
    $("out-note").textContent = "Saved to: " + c.output;
    syncProvider();
  });
  $("provider").addEventListener("change", syncProvider);
  loadLessons();

  $("form").addEventListener("submit", function (e) {
    e.preventDefault();
    var p = provider();
    if (!$("api_key").value && !p.has_key) { $("status").className = "status ng"; $("status").textContent = "Enter an API key for " + p.name + "."; return; }
    $("run").disabled = true; $("log").textContent = ""; $("status").className = "status"; $("status").textContent = "Running...";
    fetch("/api/run", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source: $("source").value, provider: p.name, model: $("model").value, api_key: $("api_key").value,
        mode: mode(), lang: $("lang").value, whisper_model: $("whisper_model").value, keep_video: $("keep_video").checked
      })
    }).then(function (r) { return r.json(); }).then(function (res) { poll(res.id); })
      .catch(function (err) { done(); $("status").className = "status ng"; $("status").textContent = String(err); });
  });
  function done() { $("run").disabled = false; }
  function poll(id) {
    fetch("/api/jobs/" + id).then(function (r) { return r.json(); }).then(function (j) {
      $("log").textContent = j.logs.map(function (l) { return "• " + l; }).join("\n");
      $("log").scrollTop = $("log").scrollHeight;
      if (j.status === "running") { setTimeout(function () { poll(id); }, 1000); return; }
      done();
      var st = $("status"); st.innerHTML = "";
      if (j.status === "done") {
        st.className = "status ok"; st.appendChild(document.createTextNode("✓ Done. "));
        var a = document.createElement("a"); a.href = "/lessons/" + encodeURIComponent(j.result) + "/"; a.target = "_blank"; a.rel = "noopener"; a.textContent = "Open lesson ↗";
        st.appendChild(a); window.open(a.href, "_blank"); loadLessons();
      } else { st.className = "status ng"; st.textContent = "✗ " + j.error; }
    }).catch(function () { setTimeout(function () { poll(id); }, 2000); });
  }
})();
</script>
</body>
</html>
"""
