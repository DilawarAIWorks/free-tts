"""
Unified Dual-Engine Neural TTS Synthesizer for Free-TTS.

Engines (both 100% free of cost, zero paid API keys):
  1. Kokoro-82M ONNX (`kokoro`): 100% local offline HD neural TTS running fast on CPU.
     Includes `am_adam` (Adam HD), `am_michael`, `am_fenrir`, `am_onyx`, `af_heart`, etc.
     Auto-downloads official Apache-2.0 model files on first run into `models/`.
  2. Microsoft Edge Neural (`edge`): Free high-naturalness multilingual neural TTS via `edge-tts`
     (300+ voices including AndrewMultilingualNeural, BrianMultilingualNeural, ChristopherNeural, etc.).

Supports:
  - Unlimited text lengths (5,000, 20,000, 100,000+ chars) via prosody-aware sentence chunking
  - Seamless PCM stitching with click-free micro-fades & exact pause insertion
  - Two-speaker dialogue mode
  - Pitch (-50..+50), Speed (-50..+100 mapped cleanly to 0.5x..2.0x), Volume (0..200%)
  - Optional Studio Broadcast Clarity filter (clean rumble cut + gentle warmth + loudness polish)
  - Crisp 192 kbps MP3 and lossless 24 kHz WAV export via FFmpeg
"""
from __future__ import annotations

import asyncio
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import AsyncIterator, Callable, Dict, List, Optional, Tuple

import httpx
import numpy as np

from .text_processor import SpeechSegment, build_speech_plan
from .voice_catalog import VoiceCatalog, VoiceInfo

TARGET_SR = 24000

KOKORO_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
KOKORO_VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"

_FFMPEG_CACHE: Optional[str] = None
_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def find_ffmpeg() -> str:
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE and Path(_FFMPEG_CACHE).is_file():
        return _FFMPEG_CACHE

    # 1. System PATH
    ff = shutil.which("ffmpeg")
    if ff:
        _FFMPEG_CACHE = ff
        return ff

    # 2. Active Python / Conda environment binary directories
    py_dir = Path(sys.executable).resolve().parent
    env_candidates = [
        py_dir / "Library" / "bin" / "ffmpeg.exe",
        py_dir / "Scripts" / "ffmpeg.exe",
        py_dir / "ffmpeg.exe",
        py_dir / "bin" / "ffmpeg",
    ]
    for cand in env_candidates:
        if cand.is_file():
            _FFMPEG_CACHE = str(cand)
            return _FFMPEG_CACHE

    # 3. Bundled imageio-ffmpeg static binary (self-contained inside Python env)
    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and Path(bundled).is_file():
            _FFMPEG_CACHE = bundled
            return _FFMPEG_CACHE
    except Exception:
        pass

    # 4. Common Windows install locations (WinGet, Chocolatey, Scoop, C:\ffmpeg)
    common_direct = [
        Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
        Path("C:/ffmpeg/bin/ffmpeg.exe"),
        Path("C:/ProgramData/chocolatey/bin/ffmpeg.exe"),
        Path.home() / "scoop" / "shims" / "ffmpeg.exe",
    ]
    for cand in common_direct:
        if cand.is_file():
            _FFMPEG_CACHE = str(cand)
            return _FFMPEG_CACHE

    winget_root = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    if winget_root.exists():
        for exe in winget_root.rglob("ffmpeg.exe"):
            _FFMPEG_CACHE = str(exe)
            return _FFMPEG_CACHE

    raise RuntimeError(
        "FFmpeg not found. Install it into the environment via `pip install imageio-ffmpeg` "
        "or system-wide via `winget install Gyan.FFmpeg`."
    )


def _apply_micro_fades(samples: np.ndarray, sr: int = TARGET_SR, fade_ms: float = 8.0) -> np.ndarray:
    """Prevent inter-chunk clicks/pops with gentle 8ms cosine edge fades."""
    n = len(samples)
    fade_n = min(n // 4, int(sr * fade_ms / 1000.0))
    if fade_n < 2:
        return samples
    out = samples.copy()
    ramp = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, fade_n, dtype=np.float32)))
    out[:fade_n] *= ramp
    out[-fade_n:] *= ramp[::-1]
    return out


def _trim_excess_edge_silence(samples: np.ndarray, sr: int = TARGET_SR, thresh: float = 0.004, pad_ms: float = 55.0) -> np.ndarray:
    """Trim awkward oversized leading/trailing silence from TTS chunks while keeping a natural breath."""
    if len(samples) == 0:
        return samples
    mask = np.abs(samples) > thresh
    if not np.any(mask):
        return samples[: int(sr * 0.12)]
    idx = np.flatnonzero(mask)
    pad = int(sr * pad_ms / 1000.0)
    start = max(0, int(idx[0]) - pad)
    end = min(len(samples), int(idx[-1]) + pad)
    return samples[start:end]


def _write_wav_float32(path: Path, samples: np.ndarray, sr: int = TARGET_SR) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _format_ffmpeg_error(exc: subprocess.CalledProcessError, action: str) -> RuntimeError:
    err_bytes = exc.stderr if isinstance(exc.stderr, (bytes, bytearray)) else (exc.stderr or "").encode("utf-8", errors="replace")
    err_lines = [ln.strip() for ln in err_bytes.decode("utf-8", errors="replace").splitlines() if ln.strip()]
    tail = " | ".join(err_lines[-3:]) if err_lines else f"exit code {exc.returncode}"
    return RuntimeError(f"FFmpeg {action} failed: {tail}")


def _decode_audio_to_float32(audio_path: Path, sr: int = TARGET_SR) -> np.ndarray:
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-y", "-i", str(audio_path),
        "-f", "s16le", "-ac", "1", "-ar", str(sr), "-",
    ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    except subprocess.CalledProcessError as exc:
        raise _format_ffmpeg_error(exc, "audio decode") from exc
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _probe_duration_sec(out_path: Path, ffmpeg: str, fallback_sec: float = 0.0) -> float:
    # 1. ffprobe if available
    ffprobe_candidates = [shutil.which("ffprobe")]
    sibling = Path(ffmpeg).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    if sibling.is_file():
        ffprobe_candidates.append(str(sibling))
    for ffprobe in ffprobe_candidates:
        if not ffprobe:
            continue
        try:
            pr = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(out_path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True,
            )
            val = float(pr.stdout.strip())
            if math.isfinite(val) and val > 0:
                return round(val, 2)
        except Exception:
            pass

    # 2. soundfile metadata (supports WAV and MP3 on modern libsndfile)
    try:
        import soundfile as sf

        info = sf.info(str(out_path))
        if info.duration and math.isfinite(info.duration) and info.duration > 0:
            return round(float(info.duration), 2)
    except Exception:
        pass

    # 3. Parse Duration from `ffmpeg -i`
    try:
        pr = subprocess.run(
            [ffmpeg, "-i", str(out_path)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False,
        )
        m = _DURATION_RE.search(pr.stderr or "")
        if m:
            hrs, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
            return round(hrs * 3600 + mins * 60 + secs, 2)
    except Exception:
        pass

    return round(max(0.0, float(fallback_sec)), 2)


def _postprocess_and_export(
    raw_wav: Path,
    out_path: Path,
    output_format: str = "mp3",
    pitch_slider: int = 0,
    volume_pct: int = 100,
    studio_polish: bool = True,
    apply_pitch_via_ffmpeg: bool = False,
    fallback_duration_sec: float = 0.0,
) -> float:
    """Apply optional pitch shift, volume, studio clarity EQ/normalization, and export MP3 or WAV."""
    ffmpeg = find_ffmpeg()
    filters: List[str] = []

    # Optional clean pitch shift (for local Kokoro voices when user adjusts Pitch slider)
    if apply_pitch_via_ffmpeg and pitch_slider != 0:
        # Map slider -100..100 -> roughly -6..+6 semitones cleanly
        semitones = max(-6.0, min(6.0, (pitch_slider / 100.0) * 6.0))
        ratio = 2.0 ** (semitones / 12.0)
        new_sr = int(round(TARGET_SR * ratio))
        inv = 1.0 / ratio
        filters.append(f"asetrate={new_sr},aresample={TARGET_SR},atempo={inv:.4f}")

    # Subtle broadcast clarity: gentle sub-rumble cut + natural presence + soft dynamics
    if studio_polish:
        filters.append("highpass=f=65")
        filters.append("equalizer=f=180:width_type=o:width=1.2:g=1.4")
        filters.append("equalizer=f=3400:width_type=o:width=1.5:g=1.2")
        filters.append("alimiter=limit=0.95:level=disabled")

    # User volume control (0..200%)
    vol = max(0.05, min(2.0, volume_pct / 100.0))
    if abs(vol - 1.0) > 0.01:
        filters.append(f"volume={vol:.3f}")

    cmd = [ffmpeg, "-y", "-i", str(raw_wav)]
    if filters:
        cmd += ["-af", ",".join(filters)]

    if output_format.lower() == "wav":
        cmd += ["-ar", str(TARGET_SR), "-ac", "1", "-c:a", "pcm_s16le", str(out_path)]
    else:
        cmd += ["-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k", str(out_path)]

    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    except subprocess.CalledProcessError as exc:
        raise _format_ffmpeg_error(exc, "audio export") from exc

    return _probe_duration_sec(out_path, ffmpeg, fallback_sec=fallback_duration_sec)


class LocalKokoroManager:
    """Lazy-loading manager for 100% local offline Kokoro-82M ONNX HD engine."""

    def __init__(self, models_dir: Path) -> None:
        self.models_dir = models_dir
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.model_path = self.models_dir / "kokoro-v1.0.onnx"
        self.voices_path = self.models_dir / "voices-v1.0.bin"
        self._instance = None
        self._lock = asyncio.Lock()

    def is_ready(self) -> bool:
        return self.model_path.exists() and self.voices_path.exists() and self.model_path.stat().st_size > 10_000_000

    async def _download_file(self, url: str, dest: Path, label: str, on_progress: Optional[Callable[[str, int], None]] = None) -> None:
        tmp = dest.with_suffix(dest.suffix + ".part")
        async with httpx.AsyncClient(follow_redirects=True, timeout=300.0) as client:
            async with client.stream("GET", url) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("content-length", 0))
                done = 0
                with tmp.open("wb") as fh:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                        fh.write(chunk)
                        done += len(chunk)
                        if total > 0 and on_progress:
                            pct = int(min(99, (done / total) * 100))
                            on_progress(f"Downloading {label} ({done // (1024 * 1024)}/{total // (1024 * 1024)} MB)...", pct)
        tmp.replace(dest)

    async def ensure_loaded(self, on_progress: Optional[Callable[[str, int], None]] = None):
        async with self._lock:
            if not self.model_path.exists() or self.model_path.stat().st_size < 10_000_000:
                await self._download_file(KOKORO_MODEL_URL, self.model_path, "Kokoro-82M HD Model", on_progress)
            if not self.voices_path.exists() or self.voices_path.stat().st_size < 1_000_000:
                await self._download_file(KOKORO_VOICES_URL, self.voices_path, "Kokoro HD Voices", on_progress)
            if self._instance is None:
                import onnxruntime as ort
                from kokoro_onnx import Kokoro

                def _build_optimized_kokoro():
                    opts = ort.SessionOptions()
                    opts.intra_op_num_threads = max(2, os.cpu_count() or 4)
                    opts.inter_op_num_threads = 1
                    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                    sess = ort.InferenceSession(
                        str(self.model_path),
                        sess_options=opts,
                        providers=["CPUExecutionProvider"],
                    )
                    return Kokoro.from_session(sess, str(self.voices_path))

                self._instance = await asyncio.to_thread(_build_optimized_kokoro)
            return self._instance

    async def synthesize_chunk(self, text: str, voice_name: str, speed: float = 1.0, lang: str = "en-us") -> np.ndarray:
        kokoro = await self.ensure_loaded()
        clamped_speed = max(0.55, min(1.85, float(speed)))
        samples, sr = await asyncio.to_thread(kokoro.create, text, voice=voice_name, speed=clamped_speed, lang=lang)
        arr = np.asarray(samples, dtype=np.float32)
        if len(arr) == 0:
            return np.zeros(int(TARGET_SR * 0.12), dtype=np.float32)
        if sr != TARGET_SR and len(arr) > 10:
            # Linear resample to TARGET_SR cleanly
            x_old = np.linspace(0.0, 1.0, len(arr), dtype=np.float32)
            new_len = int(round(len(arr) * TARGET_SR / float(sr)))
            x_new = np.linspace(0.0, 1.0, new_len, dtype=np.float32)
            arr = np.interp(x_new, x_old, arr).astype(np.float32)
        return _apply_micro_fades(_trim_excess_edge_silence(arr, sr=TARGET_SR), sr=TARGET_SR)


async def synthesize_edge_chunk(
    text: str,
    edge_voice: str,
    rate_slider: int = 0,
    pitch_slider: int = 0,
    preset_pitch_hz: int = 0,
    preset_rate_pct: int = 0,
) -> np.ndarray:
    """Synthesize a single chunk using free Microsoft Edge Neural TTS with timeout & Multilingual fallback."""
    import edge_tts

    # Verify FFmpeg up front so missing FFmpeg fails immediately instead of retrying cloud requests
    find_ffmpeg()

    rate_pct = max(-50, min(100, int(round(rate_slider * 0.55)) + preset_rate_pct))
    pitch_hz = max(-35, min(35, int(round(pitch_slider * 0.25)) + preset_pitch_hz))
    rate_str = f"{rate_pct:+d}%"
    pitch_str = f"{pitch_hz:+d}Hz"

    # Build resilient fallback voice sequence (handles MultilingualNeural restrictions smoothly)
    candidate_voices = [edge_voice]
    if "MultilingualNeural" in edge_voice:
        candidate_voices.append(edge_voice.replace("MultilingualNeural", "Neural"))

    primary_err: Optional[Exception] = None
    last_err: Optional[Exception] = None
    for v_idx, cand_voice in enumerate(candidate_voices):
        for attempt in range(2):
            tmp_path: Optional[Path] = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
                    tmp_path = Path(tf.name)
                # On second retry, omit custom pitch in case voice rejects SSML pitch tags
                p_arg = pitch_str if attempt == 0 else "+0Hz"
                comm = edge_tts.Communicate(text=text, voice=cand_voice, rate=rate_str, pitch=p_arg)
                await asyncio.wait_for(comm.save(str(tmp_path)), timeout=25.0)
                if not tmp_path.exists() or tmp_path.stat().st_size == 0:
                    raise RuntimeError("Empty audio received from Edge TTS.")
            except Exception as exc:
                if v_idx == 0:
                    primary_err = exc
                last_err = exc
                if tmp_path and tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass
                await asyncio.sleep(0.4 * (attempt + 1))
                continue

            # Decode outside the Edge retry loop so local FFmpeg errors surface immediately
            try:
                arr = await asyncio.to_thread(_decode_audio_to_float32, tmp_path, TARGET_SR)
                return _apply_micro_fades(_trim_excess_edge_silence(arr, sr=TARGET_SR), sr=TARGET_SR)
            finally:
                if tmp_path and tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass

    raise RuntimeError(f"Edge Neural TTS failed for '{edge_voice}': {primary_err or last_err}")


class UnifiedTTSEngine:
    """Orchestrates chunked long-form synthesis (5,000–100,000+ chars) with live progress."""

    def __init__(self, catalog: VoiceCatalog, models_dir: Path) -> None:
        self.catalog = catalog
        self.kokoro = LocalKokoroManager(models_dir)

    async def generate_stream(
        self,
        text: str,
        voice_id: str,
        out_path: Path,
        output_format: str = "mp3",
        rate_slider: int = 0,
        pitch_slider: int = 0,
        volume_pct: int = 100,
        studio_polish: bool = True,
        two_speakers: bool = False,
        voice2_id: Optional[str] = None,
        custom_dict: Optional[Dict[str, str]] = None,
    ) -> AsyncIterator[Dict]:
        """Async generator yielding live JSON-serializable progress dicts and final metadata."""
        v1 = self.catalog.get(voice_id)
        if v1 is None:
            yield {"stage": "error", "message": f"Unknown voice ID: {voice_id}"}
            return

        v2 = self.catalog.get(voice2_id) if (two_speakers and voice2_id) else v1
        if v2 is None:
            v2 = v1

        # Pick prosody-optimal chunk ceiling (420 chars for Kokoro-82M maximizes CPU speed & phrasing)
        uses_kokoro = (v1.engine == "kokoro") or (two_speakers and v2.engine == "kokoro")
        max_chunk_chars = 420 if uses_kokoro else 900

        segments = build_speech_plan(
            raw_text=text,
            max_chunk_chars=max_chunk_chars,
            two_speakers=two_speakers,
            custom_dict=custom_dict,
        )
        speech_segments = [s for s in segments if s.kind == "speech"]
        total_chunks = len(speech_segments)

        if total_chunks == 0:
            yield {"stage": "error", "message": "Please enter some spoken text to synthesize."}
            return

        # Verify FFmpeg before running long synthesis so errors surface immediately
        try:
            find_ffmpeg()
        except Exception as exc:
            yield {"stage": "error", "message": str(exc)}
            return

        # Pre-load local Kokoro model if needed (first-run one-time download)
        if uses_kokoro and not self.kokoro.is_ready():
            yield {"stage": "downloading_model", "percent": 5, "message": "Preparing local Kokoro-82M HD offline model (one-time free download)..."}
            await self.kokoro.ensure_loaded()
            yield {"stage": "downloading_model", "percent": 15, "message": "Local Kokoro-82M HD model ready."}

        # Map speed slider (-100..100) to Kokoro multiplier (0.60x..1.65x)
        kokoro_speed = 1.0 + (rate_slider / 100.0) * (0.65 if rate_slider >= 0 else 0.40)

        yield {
            "stage": "synthesizing",
            "chunk": 0,
            "total_chunks": total_chunks,
            "percent": 10,
            "message": f"Synthesizing {total_chunks} natural speech segment{'s' if total_chunks != 1 else ''}...",
        }

        speech_indices = [i for i, s in enumerate(segments) if s.kind == "speech"]
        rendered_by_idx: Dict[int, np.ndarray] = {}
        done_chunks = 0

        # Sequential chunk synthesis: optimal for local CPU Kokoro AND avoids Edge cloud burst rate-limits
        for seg_idx in speech_indices:
            seg = segments[seg_idx]
            active_voice: VoiceInfo = v2 if (two_speakers and seg.speaker == 2) else v1
            if active_voice.engine == "kokoro":
                chunk_pcm = await self.kokoro.synthesize_chunk(
                    seg.text,
                    voice_name=active_voice.engine_voice,
                    speed=kokoro_speed,
                    lang=active_voice.lang_code,
                )
            else:
                # If mixed two-speaker mode uses Kokoro + Edge, FFmpeg applies pitch_slider once globally
                edge_pitch_slider = 0 if uses_kokoro else pitch_slider
                chunk_pcm = await synthesize_edge_chunk(
                    seg.text,
                    edge_voice=active_voice.engine_voice,
                    rate_slider=rate_slider,
                    pitch_slider=edge_pitch_slider,
                    preset_pitch_hz=active_voice.default_pitch_hz,
                    preset_rate_pct=active_voice.default_rate_pct,
                )
                if total_chunks > 1:
                    await asyncio.sleep(0.25)
            rendered_by_idx[seg_idx] = chunk_pcm
            done_chunks += 1
            pct = 10 + int((done_chunks / total_chunks) * 78)
            yield {
                "stage": "synthesizing",
                "chunk": done_chunks,
                "total_chunks": total_chunks,
                "percent": pct,
                "message": f"Rendered segment {done_chunks} / {total_chunks} ({active_voice.name})",
            }

        pcm_parts: List[np.ndarray] = []
        for idx, seg in enumerate(segments):
            if seg.kind == "pause":
                sil_n = max(1, int(seg.pause_sec * TARGET_SR))
                pcm_parts.append(np.zeros(sil_n, dtype=np.float32))
            else:
                pcm_parts.append(rendered_by_idx[idx])
                pcm_parts.append(np.zeros(int(TARGET_SR * 0.14), dtype=np.float32))

        yield {"stage": "stitching", "percent": 92, "message": "Mastering & encoding seamless studio audio..."}

        full_pcm = np.concatenate(pcm_parts) if pcm_parts else np.zeros(TARGET_SR, dtype=np.float32)
        fallback_duration = round(len(full_pcm) / float(TARGET_SR), 2)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            raw_wav = Path(tf.name)
        try:
            await asyncio.to_thread(_write_wav_float32, raw_wav, full_pcm, TARGET_SR)
            duration_sec = await asyncio.to_thread(
                _postprocess_and_export,
                raw_wav,
                out_path,
                output_format,
                pitch_slider,
                volume_pct,
                studio_polish,
                uses_kokoro,
                fallback_duration,
            )
        finally:
            if raw_wav.exists():
                try:
                    raw_wav.unlink()
                except OSError:
                    pass

        yield {
            "stage": "done",
            "percent": 100,
            "duration_sec": duration_sec,
            "chunks": total_chunks,
            "message": "Audio ready!",
        }
