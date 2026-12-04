# clip2lesson

[English](README.md) | **日本語**

英語の技術系ショート動画を、**日本語のインタラクティブな学習ページ**に変換するツールです。

X（旧Twitter）や YouTube など [yt-dlp](https://github.com/yt-dlp/yt-dlp) が対応しているサイトの動画URL、またはローカルの動画ファイルを渡すだけで、文字起こし → LLM による日本語解説の作成 → 1ファイルで完結する HTML の出力までを自動で行います。

- 📖 **セクションごとの日本語解説**：直訳ではなく、理解しやすい形に再構成します。原文もワンクリックで表示できます
- ⏱️ **タイムスタンプ**：クリックで動画の該当箇所を再生します
- 💡 **用語ツールチップ**：専門用語にカーソルを合わせると、訳語と説明を表示します
- ✅ **理解度クイズ**：解答するとすぐに正誤と解説が出ます
- 🃏 **フラッシュカード**：用語集をカードで暗記できます（キーボード操作対応）
- 📊 **進捗管理**：セクションごとに「理解した」をチェックでき、ブラウザに保存されます
- 🌙 ライト/ダークモード、スマホ対応、外部通信なし

> 教材の言語は日本語が初期値ですが、英語・韓国語・中国語などにも切り替えられます。

## 仕組み

```
URL / ファイル ─► yt-dlp ─► faster-whisper（ローカル）─► LLM ─► lesson.json ─► index.html
                      └──────── または：動画を直接 Gemini に渡す ────────┘
```

LLM には **JSON（教材の中身）だけ** を出力させます（[スキーマ](docs/lesson-schema.md)）。見た目と機能は固定の HTML テンプレートが担当するため、どのモデルを使っても同じ品質の教材になります。

| モード | 処理内容 | 必要なもの |
|---|---|---|
| `whisper`（初期値） | 自分の PC で文字起こしし、テキストを LLM に送る | `faster-whisper`、任意のプロバイダ |
| `video` | 動画ファイルを Gemini に送る。画面上のスライドやコードも読み取れる | Gemini の API キーのみ |

対応プロバイダ：**Gemini**、**Anthropic（Claude）**、**OpenAI**

## 必要な環境

- [uv](https://docs.astral.sh/uv/)（推奨。適切なバージョンの Python も自動で用意してくれます）
  - macOS / Linux：`curl -LsSf https://astral.sh/uv/install.sh | sh`
  - Windows：`powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
  - uv を使わない場合は Python 3.10 以上と pip
- macOS / Windows / Linux
- [ffmpeg](https://ffmpeg.org/)（推奨。yt-dlp が映像と音声を結合するのに使います）
  - macOS：`brew install ffmpeg`
  - Windows：`winget install Gyan.FFmpeg`
- いずれかのプロバイダの API キー（Gemini は [Google AI Studio](https://aistudio.google.com/) で無料枠から試せます）

## インストール

### 使うだけなら（1行）

```bash
uv tool install "clip2lesson[all] @ git+https://github.com/177el0n/clip2lesson"
clip2lesson ui
```

`clip2lesson` コマンドがどこからでも使えるようになります。更新は `uv tool upgrade clip2lesson` です。

### クローンして使う（コードやテンプレートを編集したい場合）

```bash
git clone https://github.com/177el0n/clip2lesson.git
cd clip2lesson
uv sync --all-extras
uv run clip2lesson ui
```

コマンドの前に `uv run` を付けて実行します（例：`uv run clip2lesson "<URL>"`）。

必要なものだけ入れることもできます。例：Whisper を使わず Gemini の動画モードだけ使う場合は `uv sync --extra gemini`

<details>
<summary>uv を使わない場合（pip）</summary>

```bash
git clone https://github.com/177el0n/clip2lesson.git
cd clip2lesson
python -m venv .venv
source .venv/bin/activate        # Windows の場合: .venv\Scripts\activate
pip install -e ".[all]"
```

</details>

> 以下の例は、クローンして uv で入れた場合は `uv run clip2lesson ...` として実行してください。

## 使い方

### Web UI（おすすめ）

```bash
clip2lesson ui
```

ブラウザで `http://127.0.0.1:7860` が開きます。URL を貼り、プロバイダを選んで API キーを入力し、**Generate lesson** を押すだけです。進捗はリアルタイムで表示され、生成済みの教材は一覧から開き直せます（動画のクリック再生にも対応）。

UI は Python 標準ライブラリだけで動き、`127.0.0.1` でのみ待ち受けるため、自分の PC からしかアクセスできません。オプション：`--port 7861`、`--out <フォルダ>`、`--no-browser`

### コマンドライン

```bash
# ローカル Whisper + Gemini（キーは .env から読み込み）
clip2lesson "https://x.com/someone/status/1234567890"

# Gemini に動画を直接見せる
clip2lesson "https://x.com/someone/status/1234567890" --mode video

# Claude を使い、より高精度な文字起こしで
clip2lesson video.mp4 -p anthropic --whisper-model medium

# lesson.json を編集した後などに HTML だけ作り直す
clip2lesson render output/20261205-120000-my-video/lesson.json
```

実行するたびに `output/` に次のフォルダができます。

```
output/20261205-120000-my-video/
├── index.html      ← これを開く
├── lesson.json     ← 生成された教材データ
├── transcript.txt  ← タイムスタンプ付き文字起こし（whisper モード）
└── video.mp4       ← 動画のコピー。タイムスタンプのクリックで再生できる（--no-video で省略）
```

### API キー

UI に直接貼り付けるか、`.env.example` を `.env` にコピーして記入してください。`.env` は Git の管理対象外です。**キーは絶対にコミットしないでください。**

### API キーなしでテンプレートを試す

```bash
clip2lesson render examples/sample_lesson.json --out output/sample
```

## 利用上の注意

clip2lesson は**個人の学習用**のツールです。

- ダウンロード元のサービスの利用規約と、動画制作者の権利を尊重してください。
- ダウンロードした動画を再配布したり、他人のコンテンツを再現した教材を無断で公開したりしないでください。共有する場合は元の投稿へのリンクにしましょう。
- 動画や文字起こしは、選んだ LLM プロバイダに送信されます。無料枠では入力がモデル改善に使われる場合があるので、各社のデータポリシーを確認してください。

## 今後の予定

[English README の Roadmap](README.md#roadmap) を参照してください。Issue や Pull Request を歓迎します。

## ライセンス

ライセンスは未定です。追加されるまでは、すべての権利を作者が保持します。
