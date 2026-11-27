# FreeTTS — Local HD Neural Speech Studio

A **100% free**, locally hosted neural Text-to-Speech web studio powered by **Kokoro-82M ONNX (100% Local Offline HD)** and **Microsoft Edge Neural TTS (300+ Free Multilingual HD Voices)** — with **zero CAPTCHA**, **zero API keys**, and **long-form script support up to 120,000 characters** per generation.

Built for YouTube narrators, documentary creators, audiobook producers, storytellers, and podcast scripts.

---

## Features

- **Dual Free Neural Engines in One Studio:**
  - **Local Offline HD (Kokoro-82M ONNX):** 24 curated offline voices running fast on CPU with zero internet required after the one-time automatic model download — featuring **Adam HD (`am_adam`)**, Michael HD, Fenrir HD, Onyx HD, Heart, Bella HD, George UK, Lewis UK, Emma UK, plus Spanish, French, Hindi, and Italian voices.
  - **Edge Neural HD (`edge-tts`):** 21 curated voices out of the box — including **Adam HD (Neural Studio)**, Andrew HD, Brian HD, Christopher, Ava HD, Emma HD, Urdu (`Asad`, `Uzma`), Hindi (`Madhur`), Arabic (`Hamed`), Spanish (`Alvaro`), and Multilingual voices — plus **1-click expansion to 300+ global neural voices** across 70+ languages.
- **Long-Form Script Engine (5,000–120,000 Characters):** Prosody-aware sentence and paragraph chunking with click-free cosine micro-fades, automatic silence trimming, natural paragraph breaths, and real-time Server-Sent Events (SSE) progress streaming.
- **Natural Pronunciation & Text Cleanup:**
  - Automatically strips pasted Markdown formatting (`# headings`, `**bold**`, `*italic*`, `` `code` ``, `[links](url)`, bullet points).
  - Expands currency shorthand (`$15M` → `15 million dollars`, `$1.4B` → `1.4 billion dollars`), percentages, and common abbreviations (`vs.`, `e.g.`, `i.e.`, `etc.`, `U.S.`, `B.C.E.`).
  - Editable **Custom Pronunciation Dictionary** (whole-word matching, saved locally) for historical names, brands, and foreign terms.
- **Studio Controls & Post-Processing:**
  - Quick pause chips: `[pause:short]` (`0.35s`), `[pause:medium]` (`0.75s`), `[pause:long]` (`1.35s`), or custom durations like `[pause:1.5s]`.
  - **Two-Speaker Dialogue Mode** (`Speaker 1:` / `Speaker 2:` or `[S1]` / `[S2]`).
  - **Speed**, **Pitch**, and **Volume** sliders with persistent settings.
  - **Studio Clarity EQ:** Optional broadcast filter chain (65 Hz rumble high-pass, subtle warmth & vocal presence EQ, soft limiter).
  - **File Import:** Upload `.txt`, `.md`, `.srt` (auto-strips timestamps & numbering), or `.docx` scripts (up to 5 MB).
  - **Export & History:** Crisp **192 kbps MP3** or lossless **24 kHz WAV** export, built-in Studio Player with playback speed control (`0.85x`–`1.5x`), persistent history, and **ZIP All** batch download.
- **Zero External FFmpeg Setup Required:** Uses `imageio-ffmpeg` out of the box (and automatically detects system/Conda FFmpeg if installed).

---

## Prerequisites

- **Python 3.10, 3.11, or 3.12** (Python **3.11** recommended)
- **Git** (to clone the repository)
- **~500 MB free disk space** (for Python dependencies and the one-time Kokoro-82M offline model download)
- **Internet connection** on first run (to install packages, download the Kokoro-82M model files once, or use Edge Neural voices). Once downloaded, all **Local Offline HD (Kokoro)** voices work completely offline.

---

## Step-by-Step Installation Guide

### Step 1: Clone the Repository

Open **PowerShell / Command Prompt** (Windows) or **Terminal** (macOS / Linux) and run:

```bash
git clone https://github.com/DilawarAIWorks/free-tts.git
cd free-tts
```

---

### Step 2: Create a Python Environment & Install Dependencies

Choose **Option A (Standard Python `venv` — recommended for most users)** or **Option B (Conda)**.

#### Option A: Using Standard Python `venv`

**Windows (PowerShell or CMD):**
```powershell
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

#### Option B: Using Conda (Miniconda / Anaconda)

```bash
conda create -y -n free-tts python=3.11
conda activate free-tts
pip install -r requirements.txt
```

---

### Step 3: Launch FreeTTS Studio

#### On Windows (One-Click Launcher)

Double-click **[run_free_tts.bat](./run_free_tts.bat)** in the project folder.

The launcher automatically detects your `.venv`, `venv`, Conda `free-tts` environment, or system Python, starts the local FastAPI server on `http://127.0.0.1:8787`, and opens the studio in your browser automatically.

#### On Windows / macOS / Linux (Command Line)

With your virtual environment or Conda environment activated, run:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8787
```

Then open your browser and go to:

```text
http://127.0.0.1:8787
```

> **Tip:** Press `Ctrl + C` in the terminal window to stop the server.

---

### Step 4: First-Run Offline Model Download (Automatic)

The Kokoro-82M ONNX model files (`~337 MB` total) are **not** stored inside the Git repository. The very first time you preview or generate audio with a **Local Offline HD (Kokoro)** voice (such as `Adam HD`), FreeTTS automatically downloads the official Apache-2.0 model files into the `models/` folder:

- `models/kokoro-v1.0.onnx` (~310 MB)
- `models/voices-v1.0.bin` (~27 MB)

After this one-time download finishes, the top status pill updates to **`Local Kokoro HD Ready • 100% Free`**, and all Kokoro voices run 100% offline on your CPU.

> **Manual Download (Optional):** If you prefer to download the model files manually (for example, on a restricted network), grab `kokoro-v1.0.onnx` and `voices-v1.0.bin` from [thewh1teagle/kokoro-onnx releases (`model-files-v1.0`)](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) and place both files inside the `models/` folder.

---

## Step-by-Step Usage Guide

### 1. Choose & Preview a Voice
1. Scroll to the **Voices** section (45 curated voices load immediately).
2. Filter by **All**, **Local Offline HD** (Kokoro), or **Edge Neural HD**, or narrow down by **Language**, **Country**, **Gender**, or **★ Favorites**.
3. Click the **▶** button on any voice card to hear an instant sample preview.
4. Click a voice card to select it (default: **Adam HD**).
5. Need more languages or accents? Click **Load 300+ Global Voices** in the top-right of the Voices panel to load the complete Microsoft Edge Neural catalog.

### 2. Write or Import Your Script
- Paste any script directly into **Script Input** (supports up to **120,000 characters**).
- Or click **Import File** to upload a `.txt`, `.md`, `.srt`, or `.docx` file (`.srt` subtitles are automatically stripped of timestamps and cue numbers).
- Live **character count**, **word count**, and **estimated audio duration** update as you type.

### 3. Add Natural Pauses (Optional)
Click the quick chips below the editor — or type pause tags anywhere in your script:
- `[pause:short]` → `0.35s` pause
- `[pause:medium]` → `0.75s` pause
- `[pause:long]` → `1.35s` pause
- `[pause:1.2s]` → custom pause (`0.08s` to `5.0s`)

Blank lines between paragraphs automatically add a natural `0.42s` breathing pause.

### 4. Use Two-Speaker Dialogue Mode (Optional)
1. Enable the **Two Speakers** toggle in the Script Input header.
2. Pick a second voice from the **Speaker 2** dropdown (Speaker 1 uses your active selected voice).
3. Prefix dialogue lines with `Speaker 1:` / `Speaker 2:` (or `[S1]` / `[S2]`):

```text
Speaker 1: Welcome back to the studio. Today we are exploring a forgotten chapter of history.
Speaker 2: And wait until you hear what happened when the archives were finally opened.
```

### 5. Tune Voice Effects & Format
- Adjust **Speed** (`-100%` to `+100%`), **Pitch** (`-100` to `+100`), and **Volume** (`20%` to `200%`).
- Keep **Studio Clarity EQ** checked for clean broadcast polish (gentle low-end rumble removal, vocal warmth, presence boost, and limiting).
- Choose **MP3** (192 kbps, ideal for YouTube/podcasts) or **WAV** (lossless 24 kHz PCM for DAWs/editing).
- Keep **Remember settings** checked to save your preferences across browser sessions.

### 6. Customize Pronunciation (Optional)
1. Click **Pronunciation** in the top bar (or the book icon in the left rail).
2. Add a written term and its spoken phonetic spelling (for example, `Cao Cao` → `Tsao Tsao` or `NVIDIA` → `En-vid-ee-ah`).
3. Click **Add**, then **Save Dictionary**. Rules apply automatically using whole-word matching across all chunks.

### 7. Generate, Play & Download
1. Click **Generate Audio →** and watch real-time chunk-by-chunk progress.
2. Once finished, your track loads into the **Studio Player** on the right with playback speed control (`1x`, `1.25x`, `1.5x`, `0.85x`).
3. Click **↓** to download an individual clip, or **ZIP All** to export your entire generated history as `free_tts_audios.zip`.
4. All generated files are saved locally in `outputs/audio/`.

---

## Project Structure

```text
free-tts/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI server, SSE streaming, history & API routes
│   ├── text_processor.py    # Markdown cleanup, normalization, pause/speaker parser & chunker
│   ├── tts_engine.py        # Kokoro-82M ONNX + Edge Neural synthesis & FFmpeg mastering
│   ├── voice_catalog.py     # 45 curated voices + 300+ Edge Neural discovery
│   └── static/
│       ├── index.html       # Studio UI layout
│       ├── styles.css       # Dark & Warm Light studio theme
│       └── app.js           # Frontend state, SSE progress & audio player
├── models/                  # Created automatically on first run (gitignored)
├── outputs/                 # Generated audio, previews, history & pronunciation (gitignored)
├── requirements.txt         # Python dependencies
├── run_free_tts.bat         # Windows one-click launcher
└── README.md
```

---

## Local REST API Endpoints

FreeTTS also exposes clean local JSON/SSE endpoints when running:

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/status` | Server readiness, Kokoro model state, FFmpeg status, and voice count |
| `GET` | `/api/voices` | List curated (and loaded extended) voices |
| `POST` | `/api/voices/load-more` | Fetch and load all 300+ Microsoft Edge Neural voices |
| `POST` | `/api/preview` | Generate or return cached voice preview (`{"voice_id": "kokoro:am_adam"}`) |
| `POST` | `/api/generate` | Stream synthesis progress via SSE and save MP3/WAV output |
| `POST` | `/api/import-file` | Extract clean text from `.txt`, `.md`, `.srt`, or `.docx` |
| `GET` | `/api/history` | List generated audio clips |
| `DELETE` | `/api/history/{item_id}` | Delete a single generated audio clip |
| `DELETE` | `/api/history` | Clear all generated audio clips |
| `GET` | `/api/audio/{filename}` | Stream or download a generated audio file |
| `GET` | `/api/download-all` | Download all generated audios as a single `.zip` archive |
| `GET` / `PUT` | `/api/pronunciation` | Read or update custom pronunciation rules |

---

## Troubleshooting

- **Port `8787` is already in use:**
  Start the server on another port:
  ```bash
  uvicorn app.main:app --host 127.0.0.1 --port 8788
  ```
- **FFmpeg warning in the status bar:**
  Make sure `imageio-ffmpeg` is installed in your active environment:
  ```bash
  pip install imageio-ffmpeg
  ```
  Alternatively, install FFmpeg system-wide (`winget install Gyan.FFmpeg` on Windows, `brew install ffmpeg` on macOS, or `sudo apt install ffmpeg` on Ubuntu/Debian).
- **Edge Neural voices fail when offline or rate-limited:**
  Edge Neural voices require an active internet connection. Switch to any **Local Offline HD (Kokoro)** voice (e.g., `Adam HD`, `Michael HD`, `Heart`, `George HD`) to synthesize completely offline with no network limits.
- **Slow first generation on Kokoro voices:**
  The first Kokoro synthesis downloads `kokoro-v1.0.onnx` (~310 MB) and `voices-v1.0.bin` (~27 MB). Every run after that loads directly from local disk.

---

## Attribution

- **Kokoro-82M ONNX** runtime and model weights via [`kokoro-onnx`](https://github.com/thewh1teagle/kokoro-onnx) (Apache-2.0).
- **Microsoft Edge Neural TTS** client via [`edge-tts`](https://github.com/rany2/edge-tts).
