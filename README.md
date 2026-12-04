# clip2lesson

**English** | [日本語](README.ja.md)

Turn short technical videos into **interactive study pages in your own language**.

Paste a link to a video on X (Twitter), YouTube or any site [yt-dlp](https://github.com/yt-dlp/yt-dlp) supports, or point to a local file. clip2lesson transcribes it, asks an LLM to restructure it into a lesson, and writes a single HTML page you can open offline:

- 📖 **Explanations by section**, rewritten in your language rather than translated line by line, with the original quotes one click away
- ⏱️ **Timestamps** that jump to that moment in the video
- 💡 **Glossary tooltips**: hover any technical term to see its translation and definition
- ✅ **Quiz** with instant feedback and explanations
- 🃏 **Flashcards** for the glossary (keyboard friendly)
- 📊 **Progress tracking** per section, saved in your browser
- 🌙 Light/dark mode, mobile friendly, no external requests

> The default lesson language is Japanese, but you can pick any supported language.

## How it works

```
URL or file ─► yt-dlp ─► faster-whisper (local) ─► LLM ─► lesson.json ─► index.html
                    └──────── or: send the video straight to Gemini ──────┘
```

The LLM only produces **JSON** ([schema](docs/lesson-schema.md)). All layout and interactivity live in a fixed HTML template, so every lesson looks the same regardless of which model wrote it.

| Mode | What happens | Needs |
|---|---|---|
| `whisper` (default) | The video is transcribed on your machine, and the text is sent to the LLM | `faster-whisper`, any provider |
| `video` | The video file is uploaded to Gemini, which also reads slides and code on screen | Gemini API key only |

Supported providers: **Gemini**, **Anthropic (Claude)**, **OpenAI**. Adding another one is a single class in [`llm.py`](src/clip2lesson/llm.py).

## Requirements

- [uv](https://docs.astral.sh/uv/) (recommended; it also installs a suitable Python for you)
  - macOS / Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
  - Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
  - or Python 3.10+ with pip
- macOS, Windows or Linux
- [ffmpeg](https://ffmpeg.org/) (recommended, so yt-dlp can merge video and audio)
  - macOS: `brew install ffmpeg`
  - Windows: `winget install Gyan.FFmpeg`
  - Ubuntu/Debian: `sudo apt install ffmpeg`
- An API key for at least one provider. [Google AI Studio](https://aistudio.google.com/) offers a free tier for Gemini.

## Install

### Just use it (one line)

```bash
uv tool install "clip2lesson[all] @ git+https://github.com/177el0n/clip2lesson"
clip2lesson ui
```

This puts the `clip2lesson` command on your PATH. Update later with `uv tool upgrade clip2lesson`.

### From a clone (to edit the code or the template)

```bash
git clone https://github.com/177el0n/clip2lesson.git
cd clip2lesson
uv sync --all-extras
uv run clip2lesson ui
```

Prefix commands with `uv run` (e.g. `uv run clip2lesson "<url>"`), or activate `.venv` yourself.

Want a lighter install? Pick only what you need, e.g. `uv sync --extra gemini` for the Gemini video mode without Whisper.

<details>
<summary>Without uv (pip)</summary>

```bash
git clone https://github.com/177el0n/clip2lesson.git
cd clip2lesson
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[all]"
```

</details>

> In the examples below, run `clip2lesson ...` as `uv run clip2lesson ...` if you installed from a clone with uv.

## Usage

### Web UI (recommended)

```bash
clip2lesson ui
```

Your browser opens at `http://127.0.0.1:7860`. Paste a URL, choose a provider, paste your API key, and click **Generate lesson**. Progress is shown live, and every lesson you have generated is listed so you can reopen it (with click-to-seek video).

The UI is built on the Python standard library only and listens on `127.0.0.1`, so it is reachable only from your own machine. Options: `--port 7861`, `--out <folder>`, `--no-browser`.

### Command line

```bash
# Local Whisper + Gemini (key from .env)
clip2lesson "https://x.com/someone/status/1234567890"

# Let Gemini watch the video itself
clip2lesson "https://x.com/someone/status/1234567890" --mode video

# Claude, English lesson, more accurate transcription
clip2lesson video.mp4 -p anthropic -l en --whisper-model medium

# Re-render a saved lesson after editing lesson.json or updating the template
clip2lesson render output/20261205-120000-my-video/lesson.json
```

Each run creates a folder in `output/`:

```
output/20261205-120000-my-video/
├── index.html      ← open this
├── lesson.json     ← the generated lesson data
├── transcript.txt  ← timestamped transcript (whisper mode)
└── video.mp4       ← local copy, enables click-to-seek (skip with --no-video)
```

### API keys

Either paste the key into the UI, or copy `.env.example` to `.env` and fill it in:

```bash
cp .env.example .env
```

`.env` is git-ignored. Never commit your keys.

### Try the template without an API key

```bash
clip2lesson render examples/sample_lesson.json --out output/sample
```

## Choosing a Whisper model

| Model | Speed (CPU) | Accuracy | Notes |
|---|---|---|---|
| `tiny` / `base` | fastest | lower | quick tests |
| `small` (default) | good | good | best balance on a laptop |
| `medium` / `large-v3` | slower | best | for accented or technical speech |

The model is downloaded on first use. On Apple Silicon it runs on the CPU.

## Responsible use

clip2lesson is meant for **personal study**.

- Respect the terms of service of the platform you download from and the rights of the creators.
- Do not redistribute downloaded videos or publish generated lessons that reproduce someone else's content without permission. Link to the original post instead.
- Videos and transcripts are sent to the LLM provider you choose. Check its data policy, as free tiers may use inputs to improve their models.

## Roadmap

- [ ] Faster transcription on Apple Silicon (`mlx-whisper`)
- [ ] Use an existing subtitle or transcript file instead of transcribing
- [ ] Capture slide frames at scene changes and embed them in the lesson
- [ ] Batch mode for many URLs
- [ ] Export flashcards to Anki

Ideas and pull requests are welcome. Please open an issue first for larger changes.

## Development

```bash
uv sync --all-extras
uv run python -m unittest discover -s tests
```

Commit `uv.lock` whenever dependencies change (`uv lock`).

Project layout:

```
src/clip2lesson/
├── cli.py         # command line entry point
├── ui.py          # local web UI (standard library only)
├── pipeline.py    # orchestrates the steps
├── download.py    # yt-dlp / local files
├── transcribe.py  # faster-whisper
├── llm.py         # provider adapters
├── lesson.py      # prompt, JSON parsing and validation
├── render.py      # HTML rendering
└── templates/lesson.html.j2
```

## License

A license has not been chosen yet. Until one is added, all rights are reserved by the author.
