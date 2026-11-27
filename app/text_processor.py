"""
Smart Long-Form Text Processor for Free-TTS (Handles 5,000 to 100,000+ Characters Cleanly).

Features:
  - Cleans pasted Markdown/Docs artifacts without altering spoken meaning
  - Normalizes currency shorthand ($15M -> 15 million dollars, $1.4B -> 1.4 billion dollars),
    common abbreviations (vs., e.g., i.e., etc.), and smart punctuation for natural prosody
  - Applies user-editable Custom Pronunciation Dictionary (whole-word case-aware mapping)
  - Parses explicit pause markers: [pause:short], [pause:medium], [pause:long], [pause:0.8s]
  - Supports Two-Speaker dialogue tags (Speaker 1: / Speaker 2: or [S1] / [S2])
  - Splits arbitrarily long scripts into prosody-optimal sentence/paragraph segments with
    natural inter-paragraph breathing pauses
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional


PAUSE_PRESETS_SEC = {
    "short": 0.35,
    "medium": 0.75,
    "long": 1.35,
}

PAUSE_TOKEN_RE = re.compile(
    r"\[\s*pause\s*:\s*(short|medium|long|\d+(?:\.\d+)?\s*s?)\s*\]",
    flags=re.IGNORECASE,
)

SPEAKER_LINE_RE = re.compile(
    r"^\s*(?:\[(?:speaker\s*|s)?(1|2)\]|(?:speaker\s*|s)?(1|2)\s*:)\s*(.*)$",
    flags=re.IGNORECASE,
)

# Abbreviations where a trailing period must NOT end a sentence
NON_BREAKING_ABBREV_RE = re.compile(
    r"\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|Capt|Gen|Col|Lt|Sgt|Rev|Sen|Rep|Gov|Pres|Inc|Ltd|Corp|Co|Dept|Est|Fig|No|Vol|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|vs|etc)\.$",
    flags=re.IGNORECASE,
)


@dataclass
class SpeechSegment:
    kind: str  # "speech" or "pause"
    text: str = ""
    pause_sec: float = 0.0
    speaker: int = 1  # 1 or 2


def strip_markdown_noise(text: str) -> str:
    """Clean common Markdown syntax if user pastes a script directly from docs/notes."""
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    # Convert markdown horizontal rules (---, ***, ___) to clean paragraph breaks
    t = re.sub(r"^\s*(?:[-*_]\s*){3,}$", "", t, flags=re.MULTILINE)
    # Convert markdown headings (# Heading) to standalone lines
    t = re.sub(r"^\s{0,3}#{1,6}\s+", "", t, flags=re.MULTILINE)
    # Strip leading blockquote and unordered bullet markers
    t = re.sub(r"^\s*>\s?", "", t, flags=re.MULTILINE)
    t = re.sub(r"^\s*[-*+]\s+", "", t, flags=re.MULTILINE)
    # Remove bold/italic/code wrappers while keeping inner text
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"__(.+?)__", r"\1", t)
    t = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    # Remove markdown link URLs, keeping readable link text
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", t)
    # Normalize smart punctuation
    t = (
        t.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2014", ", ")  # em-dash -> subtle spoken clause pause
        .replace("\u2013", " to ")  # en-dash -> natural range wording
        .replace("\u2026", "...")
    )
    return t


def _has_speakable_text(text: str) -> bool:
    """Return True if text contains at least one Unicode letter or digit."""
    return bool(re.search(r"[^\W_]", text, flags=re.UNICODE))


def normalize_for_natural_pronunciation(text: str, custom_dict: Optional[Dict[str, str]] = None) -> str:
    """Apply natural spoken normalization and user pronunciation dictionary."""
    t = strip_markdown_noise(text)

    # Protect explicit [pause:...] markers so normalization and custom_dict never alter them
    pause_placeholders: List[str] = []

    def _stash_pause(m: re.Match) -> str:
        idx = len(pause_placeholders)
        pause_placeholders.append(m.group(0))
        return f" __PAUSE_TOKEN_{idx}__ "

    t = PAUSE_TOKEN_RE.sub(_stash_pause, t)

    # Expand compact currency units cleanly ($15M -> 15 million dollars, $1.4B -> 1.4 billion dollars)
    def _money_unit(m: re.Match) -> str:
        num = m.group(1)
        unit = m.group(2).upper()
        word = {"K": "thousand", "M": "million", "B": "billion", "T": "trillion"}[unit]
        return f"{num} {word} dollars"

    t = re.sub(r"\$(\d+(?:\.\d+)?)\s*([KMBT])\b", _money_unit, t, flags=re.IGNORECASE)

    # Expand common abbreviated phrases that TTS engines occasionally spell awkwardly
    replacements = [
        (r"\bvs\.(?=\s|$|[,;:])", "versus", re.IGNORECASE),
        (r"\bvs\b", "versus", re.IGNORECASE),
        (r"\be\.g\.,?(?!\w)", "for example,", re.IGNORECASE),
        (r"\bi\.e\.,?(?!\w)", "that is,", re.IGNORECASE),
        (r"\betc\.(?=\s|$|[,;:])", "et cetera", re.IGNORECASE),
        (r"\betc\b", "et cetera", re.IGNORECASE),
        (r"\bU\.S\.A\.(?=\s|$|[,;:])", "U S A", 0),
        (r"\bU\.S\.A\b", "U S A", 0),
        (r"\bU\.S\.(?=\s|$|,)", "U S", 0),
        (r"\bU\.K\.(?=\s|$|,)", "U K", 0),
        (r"\bA\.D\.(?=\s|$|,|\.)", "A D", 0),
        (r"\bB\.C\.E\.?(?=\s|$|,|\.)", "B C E", 0),
        (r"\bB\.C\.(?=\s|$|,|\.)", "B C", 0),
        (r"\b(\d+(?:\.\d+)?)%", r"\1 percent", 0),
        (r"\s*&\s*", " and ", 0),
    ]
    for pat, repl, flags in replacements:
        t = re.sub(pat, repl, t, flags=flags)

    # Apply custom user pronunciation overrides (longest keys first, whole-word safe)
    if custom_dict:
        for term in sorted(custom_dict.keys(), key=len, reverse=True):
            spoken = custom_dict[term].strip()
            clean_term = term.strip()
            if not clean_term or not spoken:
                continue
            pattern = re.compile(rf"(?<!\w){re.escape(clean_term)}(?!\w)", flags=re.IGNORECASE)
            t = pattern.sub(lambda _m, s=spoken: s, t)

    # Restore protected [pause:...] markers
    for idx, original in enumerate(pause_placeholders):
        t = t.replace(f"__PAUSE_TOKEN_{idx}__", original)

    # Clean excess spaces on individual lines while preserving paragraph newlines
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in t.split("\n")]
    return "\n".join(lines).strip()


def _split_sentences(paragraph: str) -> List[str]:
    """Split a paragraph into clean sentences without breaking on Mr., Dr., St., etc."""
    tokens = re.split(r"(?<=[.!?])\s+", paragraph.strip())
    sentences: List[str] = []
    for tok in tokens:
        tok = tok.strip()
        if not tok:
            continue
        if sentences and NON_BREAKING_ABBREV_RE.search(sentences[-1]):
            sentences[-1] = f"{sentences[-1]} {tok}"
        else:
            sentences.append(tok)
    return sentences


def _split_long_sentence(sentence: str, max_chars: int) -> List[str]:
    """Fallback clause/word splitter if a single sentence exceeds `max_chars`."""
    if len(sentence) <= max_chars:
        return [sentence]
    # Try splitting on semicolons, colons, or commas first
    clauses = re.split(r"(?<=[,;:])\s+", sentence)
    chunks: List[str] = []
    cur = ""
    for cl in clauses:
        if len(cur) + len(cl) + 1 <= max_chars:
            cur = f"{cur} {cl}".strip()
        else:
            if cur:
                chunks.append(cur)
            if len(cl) <= max_chars:
                cur = cl
            else:
                # Hard word-boundary split for ultra-long unpunctuated text
                words = cl.split(" ")
                sub = ""
                for w in words:
                    if len(sub) + len(w) + 1 <= max_chars:
                        sub = f"{sub} {w}".strip()
                    else:
                        if sub:
                            chunks.append(sub)
                        sub = w
                cur = sub
    if cur:
        chunks.append(cur)
    return chunks


def _pack_sentences(text: str, max_chars: int) -> List[str]:
    """Pack consecutive sentences cleanly up to `max_chars` without mid-sentence cuts."""
    sentences = _split_sentences(text)
    packed: List[str] = []
    cur = ""
    for sent in sentences:
        for piece in _split_long_sentence(sent, max_chars):
            if not cur:
                cur = piece
            elif len(cur) + len(piece) + 1 <= max_chars:
                cur = f"{cur} {piece}"
            else:
                packed.append(cur)
                cur = piece
    if cur:
        packed.append(cur)
    return packed


def _parse_pause_sec(raw_val: str) -> float:
    low = raw_val.strip().lower()
    if low in PAUSE_PRESETS_SEC:
        return PAUSE_PRESETS_SEC[low]
    val = float(low.rstrip("s").strip())
    return max(0.08, min(5.0, val))


def build_speech_plan(
    raw_text: str,
    max_chunk_chars: int = 420,
    two_speakers: bool = False,
    custom_dict: Optional[Dict[str, str]] = None,
    paragraph_pause_sec: float = 0.42,
) -> List[SpeechSegment]:
    """
    Build an ordered sequence of `SpeechSegment` items (speech chunks + natural pauses)
    capable of handling 5,000, 20,000, or 100,000+ character long scripts cleanly.
    """
    normalized = normalize_for_natural_pronunciation(raw_text, custom_dict=custom_dict)
    if not normalized:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", normalized) if p.strip()]
    segments: List[SpeechSegment] = []
    current_speaker = 1

    for p_idx, para in enumerate(paragraphs):
        lines = [ln.strip() for ln in para.split("\n") if ln.strip()]
        # Group consecutive lines by speaker (when two_speakers is active)
        speaker_blocks: List[tuple[int, str]] = []
        for ln in lines:
            if two_speakers:
                m = SPEAKER_LINE_RE.match(ln)
                if m:
                    spk = int(m.group(1) or m.group(2))
                    body = m.group(3).strip()
                    current_speaker = spk
                    if body:
                        if speaker_blocks and speaker_blocks[-1][0] == spk:
                            speaker_blocks[-1] = (spk, f"{speaker_blocks[-1][1]} {body}")
                        else:
                            speaker_blocks.append((spk, body))
                    continue
            if speaker_blocks and speaker_blocks[-1][0] == current_speaker:
                speaker_blocks[-1] = (current_speaker, f"{speaker_blocks[-1][1]} {ln}")
            else:
                speaker_blocks.append((current_speaker, ln))

        for b_idx, (spk, block_text) in enumerate(speaker_blocks):
            # Split block around explicit [pause:...] markers
            pos = 0
            for m in PAUSE_TOKEN_RE.finditer(block_text):
                before = block_text[pos : m.start()].strip()
                if before and _has_speakable_text(before):
                    for ch in _pack_sentences(before, max_chunk_chars):
                        if _has_speakable_text(ch):
                            segments.append(SpeechSegment(kind="speech", text=ch, speaker=spk))
                p_sec = _parse_pause_sec(m.group(1))
                segments.append(SpeechSegment(kind="pause", pause_sec=p_sec, speaker=spk))
                pos = m.end()
            tail = block_text[pos:].strip()
            if tail and _has_speakable_text(tail):
                for ch in _pack_sentences(tail, max_chunk_chars):
                    if _has_speakable_text(ch):
                        segments.append(SpeechSegment(kind="speech", text=ch, speaker=spk))

            # Subtle conversational beat between speaker turns
            if two_speakers and b_idx < len(speaker_blocks) - 1:
                segments.append(SpeechSegment(kind="pause", pause_sec=0.32, speaker=spk))

        # Natural breathing pause between paragraphs
        if p_idx < len(paragraphs) - 1 and paragraph_pause_sec > 0:
            if segments and segments[-1].kind != "pause":
                segments.append(SpeechSegment(kind="pause", pause_sec=paragraph_pause_sec, speaker=current_speaker))

    return segments


def estimate_duration_seconds(text: str, speed: float = 1.0) -> float:
    """Rough duration estimate (~150 words/min baseline)."""
    words = len(re.findall(r"\b\w+\b", text))
    base_sec = (words / 150.0) * 60.0
    pauses = sum(_parse_pause_sec(m.group(1)) for m in PAUSE_TOKEN_RE.finditer(text))
    return round((base_sec / max(0.4, speed)) + pauses, 1)
