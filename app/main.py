"""
FastAPI Backend for Free-TTS Local Studio.

Endpoints:
  - GET  /                        -> Serves refined local Studio UI
  - GET  /api/status              -> Engine status (local Kokoro model state, FFmpeg, voice count)
  - GET  /api/voices              -> Full voice catalog (curated HD + optional 300+ Edge Neural voices)
  - POST /api/voices/load-more    -> Expands catalog with all 300+ free multilingual Edge Neural voices
  - POST /api/preview             -> Generates/returns cached short natural voice sample preview
  - POST /api/generate            -> SSE streaming generation for 5,000–100,000+ chars with live progress
  - POST /api/import-file         -> Extracts clean text from uploaded .txt, .md, .srt, or .docx
  - GET  /api/history             -> Persistent list of generated audios
  - DELETE /api/history/{item_id} -> Deletes a single audio file
  - DELETE /api/history           -> Clears all generated audio history
  - GET  /api/audio/{filename}    -> Streams/serves generated audio
  - GET  /api/download-all        -> Downloads all generated audios as a single .zip
  - GET/PUT /api/pronunciation    -> Reads or updates custom pronunciation dictionary
"""
from __future__ import annotations

import io
import json
import re
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .text_processor import estimate_duration_seconds
from .tts_engine import UnifiedTTSEngine, find_ffmpeg
from .voice_catalog import VoiceCatalog

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
MODELS_DIR = BASE_DIR / "models"
OUTPUTS_DIR = BASE_DIR / "outputs"
AUDIO_DIR = OUTPUTS_DIR / "audio"
PREVIEW_DIR = OUTPUTS_DIR / "previews"
HISTORY_FILE = OUTPUTS_DIR / "history.json"
PRONUNCIATION_FILE = OUTPUTS_DIR / "pronunciation.json"

for d in (MODELS_DIR, OUTPUTS_DIR, AUDIO_DIR, PREVIEW_DIR):
    d.mkdir(parents=True, exist_ok=True)

DEFAULT_PRONUNCIATION: Dict[str, str] = {
    "Cao Cao": "Tsao Tsao",
    "NVIDIA": "En-vid-ee-ah",
    "SQL": "sequel",
    "GIF": "jif",
    "Saint-Domingue": "San Doh-mang",
}


def _load_json(path: Path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def _save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


if not PRONUNCIATION_FILE.exists():
    _save_json(PRONUNCIATION_FILE, DEFAULT_PRONUNCIATION)

catalog = VoiceCatalog()
engine = UnifiedTTSEngine(catalog=catalog, models_dir=MODELS_DIR)

app = FastAPI(title="Free-TTS Local Studio", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class GenerateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=120_000)
    voice_id: str = "kokoro:am_adam"
    output_format: str = "mp3"
    rate: int = Field(0, ge=-100, le=100)
    pitch: int = Field(0, ge=-100, le=100)
    volume: int = Field(100, ge=0, le=200)
    studio_polish: bool = True
    two_speakers: bool = False
    voice2_id: Optional[str] = None
    title: Optional[str] = None


class PreviewRequest(BaseModel):
    voice_id: str


class PronunciationUpdate(BaseModel):
    entries: Dict[str, str]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
async def api_status():
    ff_ok = True
    try:
        find_ffmpeg()
    except Exception:
        ff_ok = False
    return {
        "status": "ready",
        "kokoro_local_ready": engine.kokoro.is_ready(),
        "ffmpeg_ready": ff_ok,
        "voice_count": len(catalog.all_voices()),
        "max_chars": 120_000,
        "recommended_default_voice": "kokoro:am_adam",
    }


@app.get("/api/voices")
async def api_voices():
    return {
        "voices": catalog.all_voices(),
        "extended_loaded": catalog._edge_loaded,
    }


@app.post("/api/voices/load-more")
async def api_load_more_voices():
    total = await catalog.load_extended_edge_voices()
    return {
        "total": total,
        "voices": catalog.all_voices(),
        "extended_loaded": catalog._edge_loaded,
    }


@app.post("/api/preview")
async def api_preview(req: PreviewRequest):
    voice = catalog.get(req.voice_id)
    if voice is None and req.voice_id.startswith("edge:") and not catalog._edge_loaded:
        await catalog.load_extended_edge_voices()
        voice = catalog.get(req.voice_id)
    if voice is None:
        raise HTTPException(status_code=404, detail="Voice not found.")

    safe_key = re.sub(r"[^a-zA-Z0-9_-]", "_", voice.id)
    preview_path = PREVIEW_DIR / f"preview_{safe_key}.mp3"

    if not preview_path.exists() or preview_path.stat().st_size < 1000:
        sample_lines = {
            "Urdu": "سلام! یہ فری ٹی ٹی ایس اسٹوڈیو کی قدرتی آواز کا نمونہ ہے۔",
            "Hindi": "नमस्ते! यह फ्री टीटीएस स्टूडियो की प्राकृतिक आवाज़ का नमूना है।",
            "Arabic": "مرحباً، هذه عينة صوتية طبيعية عالية الجودة من استوديو النطق المحلي.",
            "Spanish": "Hola, esta es una muestra de voz natural de alta definición para tus narraciones.",
            "French": "Bonjour, ceci est un échantillon de voix naturelle haute définition pour vos narrations.",
            "Italian": "Ciao, questo è un campione di voce naturale ad alta definizione per le tue narrazioni.",
            "German": "Hallo, dies ist eine natürliche Sprachprobe in Studioqualität für Ihre Erzählungen.",
            "Portuguese": "Olá, esta é uma amostra de voz natural em alta definição para suas narrações.",
            "Japanese": "こんにちは。これは自然で高品質なナレーション音声のサンプルです。",
            "Korean": "안녕하세요. 자연스럽고 선명한 내레이션 음성 샘플입니다.",
            "Chinese": "你好，这是自然清晰的演播室级语音样本。",
        }
        sample_text = sample_lines.get(
            voice.language,
            f"Hello, I am {voice.name}. Built for natural, studio-grade narration with crisp pronunciation on long scripts.",
        )
        try:
            async for ev in engine.generate_stream(
                text=sample_text,
                voice_id=voice.id,
                out_path=preview_path,
                output_format="mp3",
                studio_polish=True,
            ):
                if ev.get("stage") == "error":
                    if preview_path.exists():
                        preview_path.unlink(missing_ok=True)
                    raise HTTPException(status_code=500, detail=ev.get("message", "Preview failed."))
        except HTTPException:
            raise
        except Exception as exc:
            if preview_path.exists():
                preview_path.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail=str(exc))

    return {"url": f"/api/preview-audio/{preview_path.name}", "voice_name": voice.name}


@app.get("/api/preview-audio/{filename}")
async def serve_preview_audio(filename: str):
    clean = Path(filename).name
    p = PREVIEW_DIR / clean
    if not p.exists():
        raise HTTPException(status_code=404, detail="Preview audio not found.")
    return FileResponse(p, media_type="audio/mpeg")


@app.post("/api/generate")
async def api_generate(req: GenerateRequest):
    voice = catalog.get(req.voice_id)
    if (
        (voice is None and req.voice_id.startswith("edge:"))
        or (req.two_speakers and req.voice2_id and catalog.get(req.voice2_id) is None and req.voice2_id.startswith("edge:"))
    ) and not catalog._edge_loaded:
        await catalog.load_extended_edge_voices()
        voice = catalog.get(req.voice_id)
    if voice is None:
        raise HTTPException(status_code=404, detail="Selected voice not found.")

    fmt = "wav" if req.output_format.lower() == "wav" else "mp3"
    item_id = uuid.uuid4().hex[:10]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (req.title or req.text[:32]).strip()).strip("_")[:28] or "narration"
    filename = f"{ts}_{slug}_{item_id}.{fmt}"
    out_path = AUDIO_DIR / filename
    custom_dict = _load_json(PRONUNCIATION_FILE, DEFAULT_PRONUNCIATION)

    async def event_stream():
        t_start = time.perf_counter()
        try:
            async for ev in engine.generate_stream(
                text=req.text,
                voice_id=req.voice_id,
                out_path=out_path,
                output_format=fmt,
                rate_slider=req.rate,
                pitch_slider=req.pitch,
                volume_pct=req.volume,
                studio_polish=req.studio_polish,
                two_speakers=req.two_speakers,
                voice2_id=req.voice2_id,
                custom_dict=custom_dict,
            ):
                if ev.get("stage") == "error":
                    if out_path.exists():
                        out_path.unlink(missing_ok=True)
                elif ev.get("stage") == "done":
                    elapsed = round(time.perf_counter() - t_start, 2)
                    entry = {
                        "id": item_id,
                        "filename": filename,
                        "url": f"/api/audio/{filename}",
                        "title": (req.title or req.text[:58].replace("\n", " ")).strip(),
                        "voice_id": voice.id,
                        "voice_name": voice.name,
                        "engine": voice.engine,
                        "format": fmt,
                        "chars": len(req.text),
                        "duration_sec": ev.get("duration_sec", 0.0),
                        "elapsed_sec": elapsed,
                        "created_at": datetime.now().strftime("%b %d, %H:%M"),
                        "size_bytes": out_path.stat().st_size if out_path.exists() else 0,
                    }
                    history: List[Dict] = _load_json(HISTORY_FILE, [])
                    history.insert(0, entry)
                    _save_json(HISTORY_FILE, history[:100])
                    ev["item"] = entry
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            if out_path.exists():
                out_path.unlink(missing_ok=True)
            err_payload = {"stage": "error", "message": str(exc)}
            yield f"data: {json.dumps(err_payload)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/import-file")
async def api_import_file(file: UploadFile = File(...)):
    name = (file.filename or "").lower()
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 5 MB).")

    if name.endswith(".docx"):
        from docx import Document
        doc = Document(io.BytesIO(raw))
        text = "\n\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())
    elif name.endswith(".srt"):
        decoded = raw.decode("utf-8", errors="replace")
        # Strip SRT index numbers and timestamps cleanly
        blocks = re.split(r"\r?\n\r?\n", decoded.strip())
        lines = []
        for b in blocks:
            parts = [ln.strip() for ln in b.splitlines() if ln.strip()]
            body = [ln for ln in parts if not re.match(r"^\d+$", ln) and "-->" not in ln]
            if body:
                lines.append(" ".join(body))
        text = "\n\n".join(lines)
    else:
        text = raw.decode("utf-8", errors="replace").strip()

    return {
        "filename": file.filename,
        "text": text,
        "chars": len(text),
        "estimated_sec": estimate_duration_seconds(text),
    }


@app.get("/api/history")
async def api_history():
    history: List[Dict] = _load_json(HISTORY_FILE, [])
    # Prune missing files quietly
    valid = [h for h in history if (AUDIO_DIR / h["filename"]).exists()]
    if len(valid) != len(history):
        _save_json(HISTORY_FILE, valid)
    return {"items": valid}


@app.delete("/api/history/{item_id}")
async def api_delete_history_item(item_id: str):
    history: List[Dict] = _load_json(HISTORY_FILE, [])
    remaining = []
    for h in history:
        if h["id"] == item_id:
            p = AUDIO_DIR / h["filename"]
            if p.exists():
                p.unlink()
        else:
            remaining.append(h)
    _save_json(HISTORY_FILE, remaining)
    return {"ok": True}


@app.delete("/api/history")
async def api_clear_history():
    for p in AUDIO_DIR.glob("*"):
        if p.is_file():
            try:
                p.unlink()
            except OSError:
                pass
    _save_json(HISTORY_FILE, [])
    return {"ok": True}


@app.get("/api/audio/{filename}")
async def api_serve_audio(filename: str):
    clean = Path(filename).name
    p = AUDIO_DIR / clean
    if not p.exists():
        raise HTTPException(status_code=404, detail="Audio file not found.")
    media_type = "audio/wav" if clean.lower().endswith(".wav") else "audio/mpeg"
    return FileResponse(p, media_type=media_type, filename=clean)


@app.get("/api/download-all")
async def api_download_all():
    history: List[Dict] = _load_json(HISTORY_FILE, [])
    files = [AUDIO_DIR / h["filename"] for h in history if (AUDIO_DIR / h["filename"]).exists()]
    if not files:
        raise HTTPException(status_code=404, detail="No generated audios available to download.")

    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=f.name)
    mem.seek(0)
    return StreamingResponse(
        mem,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="free_tts_audios.zip"'},
    )


@app.get("/api/pronunciation")
async def api_get_pronunciation():
    return {"entries": _load_json(PRONUNCIATION_FILE, DEFAULT_PRONUNCIATION)}


@app.put("/api/pronunciation")
async def api_put_pronunciation(req: PronunciationUpdate):
    cleaned = {k.strip(): v.strip() for k, v in req.entries.items() if k.strip() and v.strip()}
    _save_json(PRONUNCIATION_FILE, cleaned)
    return {"entries": cleaned}
