"""
Text-to-speech via edge-tts (Microsoft Neural — free, no API key required).

edge-tts uses the same engine as Azure Cognitive Services Neural TTS but at
zero cost through the Edge browser TTS endpoint.  No account, no key, no rate
limits at our posting frequency.

edge-tts depends on an undocumented Microsoft endpoint that can refuse cloud
IPs (e.g. GitHub Actions), so gTTS (Google Translate TTS — free, no key) is a
hard fallback: if edge-tts fails for any reason we still ship a real voiceover
rather than a silent Short.

ElevenLabs is retained as an optional upgrade: set ELEVENLABS_API_KEY +
ELEVENLABS_VOICE_ID to override the free engine on any run.

synthesize_voice() returns (audio_path, word_timings) where word_timings is a
list of (word, start_seconds, end_seconds). The timings drive the karaoke
captions in render.py.

Voice pool — three deep Microsoft Neural voices tuned for the Stoic niche:
  Guy         — deep, dominant American; closest to high-view Stoic Shorts style
  Ryan        — deep British, measured and philosophical
  Christopher — authoritative American, confident narrator register
Rotates analytics-weighted once each voice has ≥5 posts of view data; uses LRU
equal rotation before that.
"""
import asyncio
import csv
import json
import os
import re
import subprocess
import outages
import proc
import sys
from datetime import date
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Voice pool — edge-tts Microsoft Neural (free)
# ---------------------------------------------------------------------------

# edge-tts free voice pool. "Guy" was DROPPED — it averaged 152v across 12 posts,
# far below Christopher (428v) and the paid ElevenLabs voices; channel_report
# flagged it as the single worst voice. Christopher leads (best free performer).
# Free edge-tts pool, upgraded to Microsoft's newest-generation narrators.
# Andrew and (free) Brian are a different class from the old Guy/Christopher
# voices — deep, warm, podcast-natural. Each entry carries its own rate/pitch
# profile, and all edge output runs through _master_voice() (warmth EQ + gentle
# compression) to close the gap with ElevenLabs. Goal: once analytics show a
# tuned free voice matching paid Brian (852v / 93% retention), drop ElevenLabs.
VOICE_POOL = [
    # 2026-08-30 OWNER'S EAR OVERRULES THE VIEW COUNT. He sent
    # youtube.com/shorts/kIjqfJvj3Ps and said "the voice on this short was
    # better use this one". That post is Steffan.
    #
    # Two days earlier he said "remove the less popular voice", and by views
    # that was Steffan (median day-3 70 vs 44 for Christopher). But z = -1.52
    # never reached significance, the sample straddles a period when reach was
    # collapsing for reasons still unidentified, and view count is a terrible
    # proxy for whether a voice sounds like a person. On a creative call with
    # a weak statistic, the ear wins.
    #
    # ONE narrator still holds: the channel used eight across 222 posts, and
    # the single thing surviving faceless channels share is one unmistakable
    # voice. This swaps which one, it does not reopen the rotation.
    {"name": "Steffan", "id": "en-US-SteffanNeural", "rate": "-4%", "pitch": "-6Hz"},
]


# ElevenLabs A/B: analytics say the paid voices dominate (Brian 852v, Adam 728v
# vs the free edge voices' ~150–430v). To switch, add ONE secret —
# ELEVENLABS_API_KEY — and it defaults to Brian automatically. Override the voice
# with ELEVENLABS_VOICE_ID. If the paid call ever fails it falls back to edge-tts.
_EL_KEY          = os.environ.get("ELEVENLABS_API_KEY", "").strip()
_EL_BRIAN_VOICE  = "Gubgw9l4dtIoQA9YZHgx"  # "Brian" from the owner's ElevenLabs library — top performer (852v, 93% retention)
_EL_VOICE_ID     = os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or (
    _EL_BRIAN_VOICE if _EL_KEY else ""
)
# The owner's own cloned voice (owner, 2026-10-21: "your own cloned voice as a
# backup"). Brian is a Voice Library voice, and its creator can withdraw it;
# if Brian fails, this voice reads the post before the free fallback does.
_EL_BACKUP_VOICE_ID   = os.environ.get("ELEVENLABS_BACKUP_VOICE_ID", "").strip()
_EL_BACKUP_VOICE_NAME = os.environ.get("ELEVENLABS_BACKUP_VOICE_NAME", "").strip() or "Owner clone"


# The style lab's narrator (src/style_lab.py NEW_VOICE, decisions 2026-12-17): when set to
# (voice_id, name) it speaks FIRST; the usual voices follow as the fallback, and the caller
# airs the day's normal edit when anyone but this voice spoke. None = Brian, as always.
VOICE_OVERRIDE: tuple[str, str] | None = None


def _el_voices() -> list[tuple[str, str]]:
    """ElevenLabs voices to try, in order: (voice_id, name logged in posts.csv)."""
    out = [(_EL_VOICE_ID, "Brian" if _EL_VOICE_ID == _EL_BRIAN_VOICE else "ElevenLabs")]
    if _EL_BACKUP_VOICE_ID and _EL_BACKUP_VOICE_ID != _EL_VOICE_ID:
        out.append((_EL_BACKUP_VOICE_ID, _EL_BACKUP_VOICE_NAME))
    if VOICE_OVERRIDE:
        out = [tuple(VOICE_OVERRIDE)] + [v for v in out if v[0] != VOICE_OVERRIDE[0]]
    return out

# Pitch/formant depth. <1.0 deepens; 1.0 disables it entirely.
# DEFAULT 1.0 — OFF. Two rounds of pitch manipulation produced a chipmunk (a
# hardcoded sample rate) and then a voice the owner still disliked. The lesson
# is that processing cannot substitute for casting: pick a voice that is
# already deep instead of squeezing a light one. Ryan is deep on its own.
# The machinery stays, correct and tested, for the case where a chosen voice
# needs a nudge — but it no longer runs by default.
VOICE_DEPTH = float(os.environ.get("REEL_VOICE_DEPTH", "1.0"))

MIN_POSTS_FOR_WEIGHT = 5

WordTiming = tuple  # (word: str, start: float, end: float)


def _load_analytics() -> dict[str, int]:
    """Return {video_id: peak_views} from data/analytics.csv."""
    ROOT = Path(__file__).resolve().parent.parent
    path = ROOT / "data" / "analytics.csv"
    if not path.exists():
        return {}
    peak: dict[str, int] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vid = row.get("video_id", "").strip()
            v = int(row.get("views") or 0)
            if vid and v > peak.get(vid, 0):
                peak[vid] = v
    return peak


def pick_voice(rows: list[dict]) -> dict:
    """Return a voice from VOICE_POOL using analytics-weighted selection.

    Strategy:
      - Exploration (< MIN_POSTS_FOR_WEIGHT data per voice): LRU rotation.
      - Exploitation (enough data): block most-recent, pick highest avg-views.
    """
    analytics = _load_analytics()

    def avg_views(voice_name: str) -> float | None:
        matching = [r for r in outages.keep(rows)
                    if r.get("voice_name") == voice_name and r.get("video_id")]
        if len(matching) < MIN_POSTS_FOR_WEIGHT:
            return None
        return sum(analytics.get(r["video_id"], 0) for r in matching) / len(matching)

    avgs = {v["name"]: avg_views(v["name"]) for v in VOICE_POOL}
    recent_voices = [r.get("voice_name") for r in reversed(rows) if r.get("voice_name")]
    block = recent_voices[0] if recent_voices else None

    if any(val is None for val in avgs.values()):
        candidates = [v for v in VOICE_POOL if v["name"] != block] or VOICE_POOL
        return candidates[date.today().toordinal() % len(candidates)]

    candidates = [v for v in VOICE_POOL if v["name"] != block] or VOICE_POOL
    return max(candidates, key=lambda v: avgs.get(v["name"], 0))


# ---------------------------------------------------------------------------
# Audio validation
# ---------------------------------------------------------------------------

def _audio_ok(audio_path: Path) -> bool:
    """Return True if the audio file exists and has meaningful content (>100 bytes)."""
    try:
        return audio_path.exists() and audio_path.stat().st_size > 100
    except Exception:
        return False


def _mean_volume_db(audio_path: Path) -> float:
    """Return the mean volume in dB via ffmpeg volumedetect.

    Real speech sits around -35..-15 dB; digital silence reports about -91 dB.
    Returns -91.0 if it can't be measured, so callers treat 'unknown' as silent.
    """
    try:
        out = proc.run(
            ["ffmpeg", "-i", str(audio_path), "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True,
        )
        m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?) dB", out.stderr)
        return float(m.group(1)) if m else -91.0
    except Exception:
        return -91.0


def _voice_audio_is_real(audio_path: Path, text: str) -> tuple[bool, float, float]:
    """Guard against silent / truncated voiceovers reaching the render.

    A voiceover is 'real' only if it is non-empty, long enough for the script
    (>= ~0.1s per word, floor 1.5s), and actually audible (mean volume above
    -50 dB — well above the ~-91 dB of silence). Returns (ok, duration, mean_dB)
    so the caller can log the numbers either way.
    """
    if not _audio_ok(audio_path):
        return False, 0.0, -91.0
    dur = _audio_duration(audio_path)
    mean_db = _mean_volume_db(audio_path)
    n_words = len(_tokenize(text))
    min_dur = max(1.5, 0.10 * n_words)
    ok = dur >= min_dur and mean_db > -50.0
    return ok, dur, mean_db


# ---------------------------------------------------------------------------
# edge-tts synthesis (primary)
# ---------------------------------------------------------------------------

async def _edge_stream(text: str, out_path: Path, voice_id: str,
                       rate: str = "+0%", pitch: str = "-8Hz") -> list:
    """Async core: stream edge-tts, collect audio + word boundaries.

    rate/pitch come from the voice's profile in VOICE_POOL. (A previous global
    -15% slowdown read as "too slow" — keep adjustments per-voice and subtle.)
    """
    import edge_tts  # lazy import keeps startup fast when EL override is used

    communicate = edge_tts.Communicate(text, voice_id, rate=rate, pitch=pitch)
    audio_chunks: list[bytes] = []
    word_timings: list[tuple] = []

    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_chunks.append(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            # Microsoft reports offsets in 100-nanosecond ticks
            start = chunk["offset"] / 1e7
            dur   = chunk["duration"] / 1e7
            word_timings.append((chunk["text"], start, start + dur))

    out_path.write_bytes(b"".join(audio_chunks))
    return word_timings


def _sample_rate(audio_path: Path) -> int:
    """The file's real sample rate. Engines differ — Chatterbox writes 24 kHz,
    edge-tts 24 kHz, gTTS 22.05 kHz — and any pitch work computed against a
    hardcoded rate plays the audio at the wrong speed."""
    try:
        out = proc.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=sample_rate", "-of", "csv=p=0",
             str(audio_path)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        rate = int(out.split(",")[0])
        return rate if 8000 <= rate <= 192000 else 44100
    except Exception:  # noqa: BLE001
        return 44100


def _master_voice(audio_path: Path) -> None:
    """Studio-narrator mastering for edge-tts output (in place, best-effort).

    Raw neural TTS reads thin next to ElevenLabs. Chain: rumble cut → low-shelf
    warmth (+2.5dB @ 130Hz) → presence lift (+1.5dB @ 5kHz) → gentle 2.2:1
    compression → limiter. Timing is untouched, so word boundaries stay valid.
    Skippable with REEL_VOICE_MASTER=0. Failure leaves the original file.
    """
    if os.environ.get("REEL_VOICE_MASTER", "1") in ("0", "false", "False"):
        return
    tmp = audio_path.with_suffix(".mastered.mp3")
    # DEPTH: resample down then restore tempo. This lowers pitch AND formants
    # together, which is what actually makes a voice read as a bigger chest
    # rather than a pitch-shifted version of the same person — the owner's
    # complaint on 2026-08-07 was "very feminine male voice that does not work".
    # Duration is preserved by the matching atempo, so Chatterbox's
    # duration-estimated word timings stay valid.
    depth = ""
    if 0.5 < VOICE_DEPTH < 1.0:
        # asetrate must be computed from the file's ACTUAL rate. Hardcoding
        # 44100 was a real bug: Chatterbox writes at model.sr (24 kHz), so
        # `asetrate=44100*0.92` reinterpreted a 24 kHz stream as 40572 Hz —
        # 1.69x faster and HIGHER pitched, then atempo sped it up again to
        # 1.81x total. The owner heard it exactly right: "a chipmunk". It
        # passed my check only because I verified against a 44.1 kHz sine
        # instead of real Chatterbox output.
        rate = _sample_rate(audio_path)
        depth = (f"asetrate={int(rate * VOICE_DEPTH)},aresample={rate},"
                 f"atempo={1 / VOICE_DEPTH:.4f},")
    try:
        proc.run(
            ["ffmpeg", "-y", "-i", str(audio_path), "-af",
             f"{depth}"
             "highpass=f=70,"
             "equalizer=f=130:t=q:w=1:g=2.5,"
             "equalizer=f=5000:t=q:w=1.2:g=1.5,"
             "acompressor=threshold=-21dB:ratio=2.2:attack=15:release=180:makeup=2,"
             "alimiter=limit=0.95",
             "-c:a", "libmp3lame", "-b:a", "160k", str(tmp)],
            check=True, capture_output=True,
        )
        if tmp.exists() and tmp.stat().st_size > 1000:
            tmp.replace(audio_path)
            print("  tts: voice mastered (warmth EQ + compression)")
    except Exception as e:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        print(f"  tts: mastering skipped ({e})", file=sys.stderr)


def _synthesize_edge(text: str, out_path: Path, voice_id: str) -> tuple:
    """Run edge-tts synthesis and return (out_path, word_timings)."""
    prof = next((v for v in VOICE_POOL if v["id"] == voice_id), {})
    rate, pitch = prof.get("rate", "+0%"), prof.get("pitch", "-8Hz")
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("loop closed")
        timings = loop.run_until_complete(
            _edge_stream(text, out_path, voice_id, rate=rate, pitch=pitch))
    except RuntimeError:
        timings = asyncio.run(_edge_stream(text, out_path, voice_id, rate=rate, pitch=pitch))

    _master_voice(out_path)

    ok, dur, mean_db = _voice_audio_is_real(out_path, text)
    print(f"  tts: edge-tts audio dur={dur:.1f}s mean_vol={mean_db:.1f}dB "
          f"({'ok' if ok else 'REJECTED — silent/truncated'})")
    if not ok:
        # Empty, truncated, or silent — do NOT ship it. Raising here routes
        # synthesize_voice() to the gTTS fallback so the Short still gets a real
        # voice instead of a silent track that quietly passes downstream checks.
        raise RuntimeError(
            f"edge-tts audio unusable for voice {voice_id} "
            f"(dur={dur:.1f}s, mean_vol={mean_db:.1f}dB)."
        )

    if not timings:
        timings = _estimate_timings(text, dur)
    return out_path, timings


# ---------------------------------------------------------------------------
# gTTS synthesis (reliable fallback)
# ---------------------------------------------------------------------------
# edge-tts talks to an undocumented Microsoft Bing endpoint that frequently
# refuses connections from cloud IPs (e.g. GitHub Actions) or breaks when
# Microsoft rotates its anti-abuse token. When that happens we must still ship
# a voiceover, so gTTS (Google Translate TTS — free, no key, served from
# translate.google.com which is reachable from CI) is the safety net. It does
# not return word boundaries, so timings are estimated from the audio length.

def _synthesize_gtts(text: str, out_path: Path) -> tuple:
    """Synthesize with gTTS. Returns (out_path, estimated_word_timings)."""
    from gtts import gTTS  # lazy import — only needed when edge-tts fails

    out_path = Path(out_path)
    if out_path.suffix.lower() != ".mp3":
        out_path = out_path.with_suffix(".mp3")

    tts = gTTS(text=text, lang="en", tld="com")
    tts.save(str(out_path))

    ok, dur, mean_db = _voice_audio_is_real(out_path, text)
    print(f"  tts: gTTS audio dur={dur:.1f}s mean_vol={mean_db:.1f}dB "
          f"({'ok' if ok else 'STILL BAD'})")
    if not ok:
        raise RuntimeError(
            f"gTTS audio unusable (dur={dur:.1f}s, mean_vol={mean_db:.1f}dB) — "
            "both edge-tts and gTTS failed to produce an audible voiceover."
        )
    return out_path, _estimate_timings(text, dur)


# ---------------------------------------------------------------------------
# ElevenLabs synthesis (optional upgrade)
# ---------------------------------------------------------------------------

_EL_MODEL = os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")
_EL_SETTINGS = {
    "stability":        float(os.environ.get("ELEVENLABS_STABILITY",        "0.72")),
    "similarity_boost": float(os.environ.get("ELEVENLABS_SIMILARITY_BOOST", "0.90")),
    "style":            float(os.environ.get("ELEVENLABS_STYLE",            "0.20")),
    "use_speaker_boost": os.environ.get("ELEVENLABS_SPEAKER_BOOST", "1") not in ("0", "false"),
}
_EL_FORMAT = os.environ.get("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128")


# ---------------------------------------------------------------------------
# Chatterbox (Resemble AI, MIT) via Replicate — the PRIMARY paid-quality voice.
#
# Chosen 2026-07-29: open-source, beats ElevenLabs in blind listener tests
# (65.3% vs 24.5%), and pay-per-second on Replicate instead of a subscription.
# WanGP bundles the same model but needs a local 6GB+ GPU, which the CI runner
# does not have — the hosted API is how we use it from GitHub Actions.
#
# Tradeoff accepted: Chatterbox returns audio only, no word-level timestamps
# (ElevenLabs did), so karaoke captions use duration-estimated timings. Fine at
# our 2-word chunk granularity.
# ---------------------------------------------------------------------------
_CB_TOKEN = os.environ.get("REPLICATE_API_TOKEN", "").strip()
_CB_MODEL = os.environ.get("CHATTERBOX_MODEL", "resemble-ai/chatterbox")
# Calm, deliberate Stoic narration: Chatterbox docs say lower cfg_weight gives
# slower/more measured pacing; keep exaggeration just under neutral so it reads
# grounded rather than theatrical (matches the channel's meditative baseline).
# Measured on real samples (2026-07-30, samples/chatterbox_*.mp3): single-shot
# generation TRUNCATED the script (10.5s vs 15.3s chunked for the same 39
# words), so sentence chunking is a CORRECTNESS fix, not a stylistic one.
# OWNER PICKED VARIANT B by ear (2026-08-06): 0.45/0.35 chunked with a 0.25s
# sentence gap = 180 wpm. Not the slowest option on the table — the gaps are
# the point. They give the viewer a beat to actually look at the background
# clip between lines, which a continuous read steals. Do not "improve" this to
# the 120-150 wpm textbook range without the owner's ear on it again.
_CB_EXAGGERATION = float(os.environ.get("CHATTERBOX_EXAGGERATION", "0.45"))
_CB_CFG_WEIGHT   = float(os.environ.get("CHATTERBOX_CFG_WEIGHT", "0.35"))
# Pause inserted between sentences when chunking (seconds).
_CB_GAP          = float(os.environ.get("CHATTERBOX_SENTENCE_GAP", "0.25"))
# Run Chatterbox IN-PROCESS on the CI runner instead of calling Replicate.
# Benchmarked at ~99s/post on a 4-core GitHub runner with no GPU — and the repo
# is public, so those minutes are free. Requires torch + chatterbox-tts.
# DEFAULT ON since 2026-08-06 (owner approved variant B). Set the repo variable
# CHATTERBOX_LOCAL=0 to fall back to the hosted/edge-tts chain.
# DEFAULT OFF since 2026-08-07: the owner rejected Chatterbox's stock voice
# outright. It stays wired up (and free) so a cloned reference voice can switch
# it back on later with CHATTERBOX_LOCAL=1, but it no longer ships by default.
_CB_LOCAL        = os.environ.get("CHATTERBOX_LOCAL", "0") not in ("0", "false", "False")
# Optional voice cloning: a public URL to a short reference clip.
_CB_VOICE_REF    = os.environ.get("CHATTERBOX_VOICE_URL", "").strip()

# LOCAL voice cloning. Point this at a short recording of a real person and
# every post is spoken in THAT voice, for free, forever.
#
# The intended use is the OWNER'S OWN VOICE. That is the version of "a real
# person's voice" that is legal, free, unique to this channel, and doesn't
# depend on anyone's permission — and it is the only one compatible with
# monetisation. Cloning a public figure's voice is someone else's likeness:
# it risks the channel, and a synthetic voice putting words in a real person's
# mouth is a different thing from being inspired by them.
#
# Record ~30 seconds, quiet room, normal speaking pace, then commit it here.
CHATTERBOX_VOICE_FILE = os.environ.get(
    "CHATTERBOX_VOICE_FILE",
    str(Path(__file__).resolve().parent.parent / "assets" / "voice" / "reference.wav"),
)


def _reference_clip() -> str:
    """Path to the local reference recording, or "" if there isn't a usable one."""
    p = Path(CHATTERBOX_VOICE_FILE)
    try:
        if p.is_file() and p.stat().st_size > 20_000:   # ~1s of audio minimum
            return str(p)
    except Exception:  # noqa: BLE001
        pass
    return ""


_CB_MODEL_CACHE = None


def _sentences(text: str) -> list:
    """Split into sentences for chunked synthesis."""
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def _synthesize_chatterbox_local(text: str, out_path: Path) -> tuple:
    """Run Chatterbox in-process on the runner — no API, no key, no cost.

    Synthesizes SENTENCE BY SENTENCE and concatenates with a short pause. This
    is not cosmetic: single-shot generation silently truncated long scripts
    (measured 10.5s vs 15.3s for the same text), and the per-sentence pauses are
    what give the calm, deliberate pacing this channel wants.

    Raises on any failure so synthesize_voice() falls through to the next engine.
    """
    global _CB_MODEL_CACHE
    import torch  # heavy, optional — only imported when the local path is on
    import torchaudio
    from chatterbox.tts import ChatterboxTTS

    if _CB_MODEL_CACHE is None:
        print("  tts: loading Chatterbox locally (first call downloads weights)")
        _CB_MODEL_CACHE = ChatterboxTTS.from_pretrained(device="cpu")
    model = _CB_MODEL_CACHE
    sr = model.sr
    # Clone the reference voice when one is committed. Without it Chatterbox
    # uses its stock voice — which the owner rejected outright on 2026-08-07,
    # and which is why this whole engine is off by default.
    ref = _reference_clip()
    _clone_kwargs = {"audio_prompt_path": ref} if ref else {}
    if ref:
        print(f"  tts: cloning reference voice {Path(ref).name}")

    pieces = []
    for sentence in _sentences(text) or [text]:
        wav = model.generate(sentence, **_clone_kwargs, exaggeration=_CB_EXAGGERATION,
                             cfg_weight=_CB_CFG_WEIGHT)
        pieces.append(wav)
        if _CB_GAP > 0:
            pieces.append(torch.zeros(1, int(sr * _CB_GAP)))
    audio = torch.cat(pieces, dim=-1)

    # Chatterbox emits WAV; the rest of the pipeline expects an mp3 path.
    wav_tmp = Path(out_path).with_suffix(".cb.wav")
    torchaudio.save(str(wav_tmp), audio, sr)
    proc.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_tmp),
         "-c:a", "libmp3lame", "-b:a", "192k", str(out_path)],
        check=True, capture_output=True,
    )
    wav_tmp.unlink(missing_ok=True)

    ok, dur, mean_db = _voice_audio_is_real(out_path, text)
    wpm = len(_tokenize(text)) / (dur / 60) if dur else 0
    print(f"  tts: Chatterbox(local) dur={dur:.1f}s {wpm:.0f}wpm "
          f"mean_vol={mean_db:.1f}dB ({'ok' if ok else 'REJECTED'})")
    if not ok:
        raise RuntimeError(f"Chatterbox local audio unusable (dur={dur:.1f}s, "
                           f"mean_vol={mean_db:.1f}dB)")
    # Chatterbox output never went through mastering — only edge-tts did — so
    # it shipped raw and thin, and its stock voice reads light. Master it too:
    # depth + warmth + compression. Duration is preserved, so `dur` above (and
    # the timings estimated from it) stay correct.
    _master_voice(out_path)
    return out_path, _estimate_timings(text, dur)


def _synthesize_chatterbox(text: str, out_path: Path) -> tuple:
    """Generate a voiceover with Chatterbox via Replicate.

    Returns (out_path, estimated_word_timings). Raises on any failure so
    synthesize_voice() can fall through to the free edge-tts pool.
    """
    import time

    payload = {
        "input": {
            "prompt": text,
            "exaggeration": _CB_EXAGGERATION,
            "cfg_weight": _CB_CFG_WEIGHT,
        }
    }
    if _CB_VOICE_REF:
        payload["input"]["audio_prompt"] = _CB_VOICE_REF

    headers = {
        "Authorization": f"Bearer {_CB_TOKEN}",
        "Content-Type": "application/json",
        # Ask Replicate to hold the connection briefly so most calls return
        # a finished prediction without polling.
        "Prefer": "wait=60",
    }
    resp = requests.post(
        f"https://api.replicate.com/v1/models/{_CB_MODEL}/predictions",
        headers=headers, json=payload, timeout=180,
    )
    resp.raise_for_status()
    pred = resp.json()

    # Poll if it didn't finish within the wait window.
    deadline = time.time() + 240
    while pred.get("status") in ("starting", "processing") and time.time() < deadline:
        time.sleep(3)
        pred = requests.get(pred["urls"]["get"], headers=headers, timeout=60).json()

    if pred.get("status") != "succeeded":
        raise RuntimeError(f"Chatterbox status={pred.get('status')} "
                           f"error={str(pred.get('error'))[:200]}")

    out = pred.get("output")
    audio_url = out[0] if isinstance(out, list) and out else out
    if not isinstance(audio_url, str) or not audio_url.startswith("http"):
        raise RuntimeError(f"Chatterbox returned no audio URL (got {type(out).__name__})")

    with requests.get(audio_url, stream=True, timeout=180) as dl:
        dl.raise_for_status()
        with open(out_path, "wb") as fh:
            for chunk in dl.iter_content(chunk_size=1 << 16):
                if chunk:
                    fh.write(chunk)

    ok, dur, mean_db = _voice_audio_is_real(out_path, text)
    print(f"  tts: Chatterbox audio dur={dur:.1f}s mean_vol={mean_db:.1f}dB "
          f"({'ok' if ok else 'REJECTED — silent/truncated'})")
    if not ok:
        raise RuntimeError(f"Chatterbox audio unusable (dur={dur:.1f}s, "
                           f"mean_vol={mean_db:.1f}dB)")
    _master_voice(out_path)
    return out_path, _estimate_timings(text, dur)


def _synthesize_elevenlabs(text: str, out_path: Path, voice_id: str) -> tuple:
    """ElevenLabs path (only called when ELEVENLABS_API_KEY + VOICE_ID are set)."""
    headers = {"xi-api-key": _EL_KEY, "Content-Type": "application/json"}
    payload = {"text": text, "model_id": _EL_MODEL, "voice_settings": _EL_SETTINGS}

    try:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"
        resp = requests.post(url, headers={**headers, "Accept": "application/json"},
                             params={"output_format": _EL_FORMAT},
                             json=payload, timeout=120)
        resp.raise_for_status()
        import base64
        data = resp.json()
        out_path.write_bytes(base64.b64decode(data["audio_base64"]))
        alignment = data.get("alignment") or data.get("normalized_alignment")
        timings = _words_from_alignment(text, alignment)
        if timings and _audio_ok(out_path):
            return out_path, timings
    except Exception as e:
        print(f"  tts: ElevenLabs with-timestamps failed ({e}); trying plain endpoint")

    try:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        resp = requests.post(url, headers={**headers, "Accept": "audio/mpeg"},
                             params={"output_format": _EL_FORMAT},
                             json=payload, timeout=120)
        resp.raise_for_status()
        out_path.write_bytes(resp.content)
        if _audio_ok(out_path):
            return out_path, _estimate_timings(text, _audio_duration(out_path))
        raise ValueError("ElevenLabs plain endpoint returned empty audio")
    except Exception as e:
        # Raise rather than fall back here: synthesize_voice() falls through to
        # edge-tts itself and records the voice that really spoke. Falling back
        # inside this function made a failed call (a 401 key) log as "Brian".
        raise RuntimeError(f"ElevenLabs failed on both endpoints ({e})") from e


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# ElevenLabs character budget — sized for the Starter plan (30k chars/month).
#
# 4 posts/day x ~700 chars ≈ 84k/month, which only the Creator tier covers.
# Policy: Brian voices the FIRST N posts of each day (ELEVENLABS_POSTS_PER_DAY,
# default 1 ≈ 21k/month — fits Starter with headroom); edge-tts covers the
# rest, including backup-bank renders (they run after the day's first post, so
# they never touch paid credits). A live subscription check also refuses to
# spend when the remaining monthly credits are lower than the script needs.
# ---------------------------------------------------------------------------
EL_POSTS_PER_DAY = int(os.environ.get("ELEVENLABS_POSTS_PER_DAY", "1"))
_EL_CREDIT_BUFFER = 200  # keep a small reserve so we never hit the hard cap

# The voice that actually synthesized the last call — daily_post logs this so
# a Brian post is never attributed to an edge voice in the analytics.
LAST_VOICE_NAME = ""


def _count_posts_today() -> int:
    """Rows in data/posts.csv dated today (UTC) — mirrors the daily-cap guard."""
    import datetime
    log = Path(__file__).resolve().parent.parent / "data" / "posts.csv"
    if not log.exists():
        return 0
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    try:
        with open(log, newline="", encoding="utf-8") as f:
            return sum(1 for row in csv.reader(f) if row and row[0] == today)
    except Exception:
        return 0


def _el_credits_remaining() -> int | None:
    """Remaining monthly characters on the ElevenLabs subscription, or None if
    the check itself fails (caller then lets the synth call decide)."""
    try:
        resp = requests.get(
            "https://api.elevenlabs.io/v1/user/subscription",
            headers={"xi-api-key": _EL_KEY}, timeout=10,
        )
        resp.raise_for_status()
        d = resp.json()
        return int(d.get("character_limit", 0)) - int(d.get("character_count", 0))
    except Exception:
        return None


def _el_budget_allows(text: str) -> bool:
    """True if this post is within the daily ElevenLabs allocation AND the
    subscription has enough characters left for it."""
    n_today = _count_posts_today()
    if n_today >= EL_POSTS_PER_DAY:
        print(f"  tts: ElevenLabs daily allocation used ({n_today}/{EL_POSTS_PER_DAY} "
              f"posts today) — edge-tts for this one")
        return False
    remaining = _el_credits_remaining()
    if remaining is not None and remaining < len(text) + _EL_CREDIT_BUFFER:
        print(f"  tts: ElevenLabs credits low ({remaining} left, need "
              f"~{len(text) + _EL_CREDIT_BUFFER}) — edge-tts until the plan resets")
        return False
    if remaining is not None:
        print(f"  tts: ElevenLabs budget ok ({remaining} chars left this month)")
    return True


def synthesize_voice(text: str, out_path: Path, voice_id: str = None) -> tuple:
    """Synthesize `text` to `out_path`. Returns (out_path, word_timings).

    Order: Chatterbox LOCAL (in-process on the CI runner — open source,
    preferred over ElevenLabs in blind tests, and $0) → Chatterbox on Replicate
    → ElevenLabs (legacy, if its key still works) → free edge-tts pool → gTTS.
    Every engine failing over to the next means a dead key or an API outage
    degrades the VOICE, never the channel.
    Sets LAST_VOICE_NAME to whichever voice actually spoke.
    Raises RuntimeError only if every engine fails.
    """
    global LAST_VOICE_NAME
    if _CB_LOCAL:
        print("  tts: Chatterbox LOCAL active (in-process, no API, "
              f"exaggeration={_CB_EXAGGERATION}, cfg_weight={_CB_CFG_WEIGHT}, "
              f"sentence-chunked)")
        try:
            result = _synthesize_chatterbox_local(text, out_path)
            LAST_VOICE_NAME = "ChatterboxLocal"
            return result
        except Exception as e:  # noqa: BLE001
            print(f"  tts: local Chatterbox failed ({e}); trying next engine",
                  file=sys.stderr)

    if _CB_TOKEN:
        print(f"  tts: Chatterbox active (model {_CB_MODEL}, "
              f"exaggeration={_CB_EXAGGERATION}, cfg_weight={_CB_CFG_WEIGHT})")
        try:
            result = _synthesize_chatterbox(text, out_path)
            LAST_VOICE_NAME = "Chatterbox"
            return result
        except Exception as e:  # noqa: BLE001
            print(f"  tts: Chatterbox failed ({e}); trying next engine",
                  file=sys.stderr)

    if _EL_KEY and _EL_VOICE_ID and _el_budget_allows(text):
        voices = _el_voices()
        for n, (vid, vname) in enumerate(voices):
            print(f"  tts: ElevenLabs active (voice {vname}, {vid})")
            try:
                result = _synthesize_elevenlabs(text, out_path, vid)
                LAST_VOICE_NAME = vname
                return result
            except Exception as e:  # noqa: BLE001
                # Bad key, exhausted credits, or API outage — degrade the voice,
                # never the channel. A withdrawn library voice (Brian's creator
                # can remove it) is what the owner's own clone is for.
                more = n + 1 < len(voices)
                print(f"  tts: ElevenLabs voice {vname} failed ({e}); "
                      + ("trying the backup voice" if more else "falling back to edge-tts"))

    vid = voice_id or VOICE_POOL[0]["id"]
    name = next((v["name"] for v in VOICE_POOL if v["id"] == vid), vid)
    print(f"  tts: edge-tts voice {name} ({vid})")
    try:
        result = _synthesize_edge(text, out_path, vid)
        LAST_VOICE_NAME = name
        return result
    except Exception as e:  # noqa: BLE001
        # edge-tts is flaky from cloud IPs; never let that ship a silent Short.
        print(f"  tts: edge-tts failed ({e}); falling back to gTTS")
        out_path, timings = _synthesize_gtts(text, out_path)
        print(f"  tts: gTTS fallback succeeded -> {Path(out_path).name}")
        LAST_VOICE_NAME = "gTTS"
        return out_path, timings


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list:
    return re.findall(r"\S+", text)


def _words_from_alignment(text: str, alignment) -> list:
    """Fold ElevenLabs per-character alignment into per-word timings."""
    if not alignment:
        return []
    chars  = alignment.get("characters")
    starts = alignment.get("character_start_times_seconds")
    ends   = alignment.get("character_end_times_seconds")
    if not chars or not starts or not ends:
        return []
    if not (len(chars) == len(starts) == len(ends)):
        return []

    timings = []
    cur_chars, cur_start, cur_end = [], None, None
    for ch, st, en in zip(chars, starts, ends):
        if ch.isspace():
            if cur_chars:
                timings.append(("".join(cur_chars), cur_start, cur_end))
                cur_chars, cur_start, cur_end = [], None, None
            continue
        if cur_start is None:
            cur_start = st
        cur_end = en
        cur_chars.append(ch)
    if cur_chars:
        timings.append(("".join(cur_chars), cur_start, cur_end))
    return timings


def _estimate_timings(text: str, duration: float) -> list:
    """Spread words across duration weighted by word length."""
    words = _tokenize(text)
    if not words:
        return []
    weights = [max(1, len(w)) for w in words]
    total = sum(weights)
    timings, t = [], 0.0
    for w, wt in zip(words, weights):
        span = duration * (wt / total)
        timings.append((w, t, t + span))
        t += span
    return timings


def _audio_duration(audio_path: Path) -> float:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "json", str(audio_path),
        ])
        return float(json.loads(out)["format"]["duration"])
    except Exception:
        return 20.0


# ---------------------------------------------------------------------------
# Two-part narration: story → silent reading beat → lesson
#
# The owner's note (2026-08-07): "I have a hard time reading the quote while
# also listening to the dialogue." Reading and listening compete for the same
# channel, so the quote card used to lose that fight every time.
#
# The fix is structural, not cosmetic. The narration is synthesized as TWO
# pieces with a measured silence between them, and the boundary is handed to
# render.py so the quote card fades in exactly when the voice stops. The viewer
# reads in silence, then hears the same words spoken back as the lesson.
# ---------------------------------------------------------------------------

# How long the quote sits on screen in silence before the lesson begins.
# Long enough to read ~12 words unhurried; short enough not to feel like a
# stall on a platform where 2 seconds is an eternity.
READ_BEAT = float(os.environ.get("REEL_READ_BEAT", "2.4"))


# ---------------------------------------------------------------------------
# Voice reuse (owner 2026-11-29): a rehearsal (edit-preview.yml, DRY_RUN) saves
# its narration under the still cache (REEL_STILL_CACHE, backed by
# actions/cache in both workflows); the live post looks there first and spends
# no ElevenLabs characters. A miss synthesizes as always. Only a take that
# ElevenLabs itself spoke is kept: a free voice is cheap to make again, and a
# live post must never inherit a rehearsal's fallback voice.
# ---------------------------------------------------------------------------
VOICE_CACHE_VERSION = "v1"
VOICE_CACHE_DAYS = 21


def _voice_cache_dir() -> Path | None:
    raw = os.environ.get("REEL_STILL_CACHE", "").strip()
    if not raw:
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = Path(__file__).resolve().parent.parent / p
    p = p / "voice"
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    _prune_voice_cache(p)
    return p


_VOICE_PRUNED: set = set()


def _prune_voice_cache(d: Path) -> None:
    """Delete takes older than VOICE_CACHE_DAYS once per process: the cache is
    restored and saved by every run, so it would only grow."""
    import time as _t
    if str(d) in _VOICE_PRUNED:
        return
    _VOICE_PRUNED.add(str(d))
    cutoff = _t.time() - VOICE_CACHE_DAYS * 86400
    for f in d.iterdir():
        try:
            if f.suffix in (".mp3", ".json") and f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


def voice_cache_key(voice_id: str | None, parts: list, gaps: list, lead: float) -> str:
    """sha1 of the voice, the model and the exact text (and the silences between
    the parts, which are baked into the audio)."""
    voice = (_EL_VOICE_ID if _EL_KEY and _EL_VOICE_ID else voice_id) or ""
    if VOICE_OVERRIDE and _EL_KEY:
        voice = VOICE_OVERRIDE[0]            # the style lab's narrator has its own cache entries
    blob = json.dumps({"v": VOICE_CACHE_VERSION, "voice": voice, "model": _EL_MODEL,
                       "parts": [str(x or "").strip() for x in parts],
                       "gaps": [round(float(g), 3) for g in gaps], "lead": round(float(lead), 3)},
                      sort_keys=True)
    import hashlib
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def _elevenlabs_spoke() -> bool:
    try:
        return bool(_EL_KEY) and LAST_VOICE_NAME in {n for _, n in _el_voices()}
    except Exception:  # noqa: BLE001
        return False


def voice_cache_load(key: str, out_path: Path):
    """(out_path, timings, quote_appear, segments) from the cache, or None."""
    d = _voice_cache_dir()
    if d is None:
        return None
    mp3, meta = d / f"{key}.mp3", d / f"{key}.json"
    try:
        if not (mp3.exists() and meta.exists()):
            return None
        data = json.loads(meta.read_text(encoding="utf-8"))
        timings = [(w, float(a), float(b)) for w, a, b in data["timings"]]
        if not timings or _audio_duration(mp3) < 1.0:
            return None
        import shutil
        shutil.copyfile(mp3, out_path)
        global LAST_VOICE_NAME
        LAST_VOICE_NAME = data.get("voice_name") or LAST_VOICE_NAME
        print(f"  tts: voice reused from the rehearsal ({mp3.name[:10]}..., "
              f"{len(timings)} words): no ElevenLabs characters spent")
        return out_path, timings, float(data.get("quote_appear", 0.0)), dict(data.get("segments") or {})
    except Exception as e:  # noqa: BLE001  a bad cache entry is a miss, never an error
        print(f"  tts: voice cache unreadable ({e}); synthesizing", file=sys.stderr)
        return None


def voice_cache_save(key: str, out_path: Path, timings: list, quote_appear: float,
                     segments: dict | None = None) -> bool:
    if not _elevenlabs_spoke():
        return False
    d = _voice_cache_dir()
    if d is None:
        return False
    try:
        import shutil
        shutil.copyfile(out_path, d / f"{key}.mp3")
        (d / f"{key}.json").write_text(json.dumps({
            "timings": [[w, a, b] for w, a, b in timings], "quote_appear": quote_appear,
            "segments": segments or {}, "voice_name": LAST_VOICE_NAME}), encoding="utf-8")
        print(f"  tts: narration saved for the live post ({key[:10]}...)")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  tts: could not save the narration ({e})", file=sys.stderr)
        return False


# The silence between the quote and its explanation (owner 2026-11-29).
EXPLAIN_BEAT = float(os.environ.get("REEL_EXPLAIN_BEAT", "0.4"))


def _concat_with_gaps(paths: list, gaps: list, lead: float, out_path: Path) -> None:
    """Join the takes with real silences: `lead` before the first, gaps[i]
    after take i. Every take keeps its natural pace (no time-stretching)."""
    ms = int(lead * 1000)
    chains, labels = [], []
    for i in range(len(paths)):
        f = f"[{i}:a]"
        if i == 0 and ms:
            f += f"adelay={ms}|{ms},"
        if i < len(gaps) and gaps[i] > 0:
            f += f"apad=pad_dur={gaps[i]}"
        else:
            f += "anull"
        chains.append(f"{f}[a{i}]")
        labels.append(f"[a{i}]")
    graph = ";".join(chains) + ";" + "".join(labels) + f"concat=n={len(paths)}:v=0:a=1[out]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for pth in paths:
        cmd += ["-i", str(pth)]
    cmd += ["-filter_complex", graph, "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k", str(out_path)]
    proc.run(cmd, check=True, capture_output=True)


def synthesize_explained(story: str, quote: str, explain: str, pitch: str, out_path: Path,
                         voice_id: str = None, lead_silence: float = 0.0,
                         read_beat: float | None = None, explain_beat: float | None = None,
                         use_cache: bool = True, ask: str = "") -> tuple:
    """The explained Short's narration (owner 2026-11-29): the hook and story,
    a breath, the quote, a short beat, the explanation, then the pitch line
    (spoken straight after it, as one take). `ask` (the feedback round,
    src/feedback_ask.py) is spoken between the explanation and the pitch.

    Returns (out_path, word_timings, quote_appear_seconds, segments): word
    timings for every part, and segments = {quote_start, quote_end,
    explain_start, explain_end, [ask_start, ask_end,] pitch_start, pitch_end}
    in seconds. Raises on
    any failure: the caller falls back to today's format (a plain Short beats
    a failed post). `use_cache` False is for a bad read being voiced again."""
    story, quote = (story or "").strip(), (quote or "").strip()
    explain, pitch = (explain or "").strip(), (pitch or "").strip()
    if not (story and quote and explain):
        raise ValueError("an explained narration needs a hook, a quote and an explanation")
    lead = max(0.0, float(lead_silence))
    beat = READ_BEAT if read_beat is None else max(0.0, float(read_beat))
    ebeat = EXPLAIN_BEAT if explain_beat is None else max(0.0, float(explain_beat))
    ask = (ask or "").strip()
    tail = " ".join(x for x in (explain, ask, pitch) if x)      # pitch "" = the shorter ending (2026-12-17)
    parts, gaps = [story, quote, tail], [beat, ebeat]
    key = voice_cache_key(voice_id, parts, gaps, lead)
    if use_cache:
        hit = voice_cache_load(key, out_path)
        if hit:
            return hit
    tmps = [out_path.with_suffix(f".part{i}.mp3") for i in range(3)]
    try:
        results = []
        for text, tmp in zip(parts, tmps):
            _, tim = synthesize_voice(text, tmp, voice_id=voice_id)
            results.append((_audio_duration(tmp), list(tim or [])))
        _concat_with_gaps(tmps, gaps, lead, out_path)
        total = _audio_duration(out_path)
        (d0, t0), (d1, t1), (d2, t2) = results
        s_quote = lead + d0 + beat
        s_tail = s_quote + d1 + ebeat
        if total < s_tail:                           # concat silently produced junk
            raise RuntimeError(f"joined audio {total:.1f}s shorter than its parts ({s_tail:.1f}s)")
        timings = ([(w, a + lead, b + lead) for w, a, b in t0]
                   + [(w, a + s_quote, b + s_quote) for w, a, b in t1]
                   + [(w, a + s_tail, b + s_tail) for w, a, b in t2])
        quote_appear = lead + d0
        n_e = len(explain.split())
        tail_t = [(w, a + s_tail, b + s_tail) for w, a, b in t2]
        if len(tail_t) < 2:
            raise RuntimeError("the explanation came back without word timings")
        n_a = len(ask.split())
        n_e = min(n_e, len(tail_t) - (1 if pitch else 0) - n_a)
        if n_e < 1:
            raise RuntimeError("the explanation came back without word timings")
        q_t = [(w, a + s_quote, b + s_quote) for w, a, b in t1]
        segments = {
            "quote_start": q_t[0][1] if q_t else s_quote, "quote_end": q_t[-1][2] if q_t else s_quote + d1,
            "explain_start": tail_t[0][1], "explain_end": tail_t[n_e - 1][2],
        }
        if pitch:
            segments["pitch_start"], segments["pitch_end"] = tail_t[n_e + n_a][1], tail_t[-1][2]
        if n_a:
            segments["ask_start"], segments["ask_end"] = tail_t[n_e][1], tail_t[n_e + n_a - 1][2]
        print(f"  tts: explained narration — hook {quote_appear:.1f}s, quote {segments['quote_start']:.1f}-"
              f"{segments['quote_end']:.1f}s, explanation {segments['explain_start']:.1f}-"
              f"{segments['explain_end']:.1f}s, "
              + (f"pitch {segments['pitch_start']:.1f}-{segments['pitch_end']:.1f}s, " if pitch else "no pitch, ")
              + f"total {total:.1f}s")
        voice_cache_save(key, out_path, timings, quote_appear, segments)
        return out_path, timings, quote_appear, segments
    finally:
        for t in tmps:
            t.unlink(missing_ok=True)


def synthesize_parts(parts: list, gaps: list, out_path: Path, voice_id: str = None,
                     lead_silence: float = 0.0, use_cache: bool = True) -> tuple:
    """A narration made of several takes joined with real silences, for the
    third Short's formats (a list: hook, then "One. <quote>", its line, and so
    on; a story: hook, the retelling in pieces around its verbatim quote, the
    lesson). Like synthesize_explained: every take keeps its natural pace, the
    result is cached by the exact text, and any failure raises (the caller airs
    the day's normal edit: a post must never be lost).

    `gaps[i]` is the silence after take i (len(parts) - 1 of them). Returns
    (out_path, word_timings, first_take_end, segments): timings for every word,
    `first_take_end` = when the first take (the hook) stops, and segments =
    {"parts": [[first word start, last word end] per take], "explain_end": the
    last spoken second} (the key append_subscribe_outro reads)."""
    parts = [(p or "").strip() for p in parts]
    if len(parts) < 2 or not all(parts):
        raise ValueError("a multi-part narration needs at least two non-empty takes")
    gaps = [max(0.0, float(g)) for g in gaps]
    if len(gaps) != len(parts) - 1:
        raise ValueError("a gap after every take but the last")
    lead = max(0.0, float(lead_silence))
    key = voice_cache_key(voice_id, ["parts"] + parts, gaps, lead)
    if use_cache:
        hit = voice_cache_load(key, out_path)
        if hit:
            return hit
    tmps = [out_path.with_suffix(f".part{i}.mp3") for i in range(len(parts))]
    try:
        results = []
        for text, tmp in zip(parts, tmps):
            _, tim = synthesize_voice(text, tmp, voice_id=voice_id)
            results.append((_audio_duration(tmp), list(tim or [])))
        _concat_with_gaps(tmps, gaps + [0.0], lead, out_path)
        total = _audio_duration(out_path)
        timings, spans, offset = [], [], lead
        for (dur, tim), gap in zip(results, gaps + [0.0]):
            if not tim:
                raise RuntimeError("a take came back without word timings")
            shifted = [(w, a + offset, b + offset) for w, a, b in tim]
            timings += shifted
            spans.append([shifted[0][1], shifted[-1][2]])
            offset += dur + gap
        if total < offset - 0.5:                     # concat silently produced junk
            raise RuntimeError(f"joined audio {total:.1f}s shorter than its parts ({offset:.1f}s)")
        first_end = lead + results[0][0]
        segments = {"parts": spans, "explain_end": spans[-1][1]}
        print(f"  tts: {len(parts)}-part narration, hook {first_end:.1f}s, total {total:.1f}s")
        voice_cache_save(key, out_path, timings, first_end, segments)
        return out_path, timings, first_end, segments
    finally:
        for t in tmps:
            t.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# The subscribe outro (owner 2026-12-06: "add to the end of each reel if you
# liked this content and want to learn more about stoicism consider
# subscribing"). One FIXED line, voiced once per voice and reused from the
# voice cache (the same folder as the narrations: REEL_STILL_CACHE/voice) by
# every Short, so it costs no ElevenLabs characters after the first time.
# Whether it airs is edit_type.subscribe_wanted(); a Short without the clip
# is a normal Short: nothing here ever raises into the post.
# ---------------------------------------------------------------------------
SUBSCRIBE_TEXT = "If you liked this content and want to learn more about Stoicism, consider subscribing."
SUBSCRIBE_BEAT = float(os.environ.get("REEL_SUBSCRIBE_BEAT", "0.35"))   # silence after the last spoken part


def _subscribe_clip(voice_id: str | None, out_path: Path):
    """(timings, duration) of the fixed outro voiced like the narration, from
    the voice cache when it is there (and kept fresh while it is used), else
    synthesized once and saved. None when it cannot be made in the same voice
    as the narration: a different voice at the end would be worse than none."""
    narrator = LAST_VOICE_NAME
    key = voice_cache_key(voice_id, [SUBSCRIBE_TEXT], [], 0.0)
    hit = voice_cache_load(key, out_path)
    if hit:
        d = _voice_cache_dir()
        try:                                   # in use = not stale: the 21-day prune goes by age
            os.utime(d / f"{key}.mp3")
            os.utime(d / f"{key}.json")
        except (OSError, AttributeError, TypeError):
            pass
        timings = hit[1]
    else:
        _, timings = synthesize_voice(SUBSCRIBE_TEXT, out_path, voice_id=voice_id)
        timings = list(timings or [])
        if narrator and LAST_VOICE_NAME != narrator:
            print(f"  tts: subscribe outro came back in {LAST_VOICE_NAME}, not {narrator}: left out")
            return None
        # Listened to once here, so each Short's listen-check hears only its own
        # narration (scripts/daily_post.py): a garbled clip is never cached.
        import listen_check
        heard = listen_check.check(out_path, SUBSCRIBE_TEXT)
        if heard.ok is False:
            print(f"  tts: subscribe outro misread ({heard.reason}): left out this time")
            return None
        voice_cache_save(key, out_path, timings, 0.0)
    if narrator and LAST_VOICE_NAME != narrator:
        return None
    if len(timings) != len(SUBSCRIBE_TEXT.split()):
        return None
    return timings, _audio_duration(out_path)


def append_subscribe_outro(audio_path: Path, timings: list, segments: dict,
                           voice_id: str | None = None):
    """Add the subscribe line after the last spoken part of an explained
    narration (the pitch, else the feedback ask, else the explanation): a
    short beat, then the one cached clip. Returns (word timings,
    segments with outro_start / outro_end) and rewrites `audio_path` to the
    longer track; None, with the audio untouched, when anything fails."""
    audio_path = Path(audio_path)
    clip, joined = audio_path.with_suffix(".outro.mp3"), audio_path.with_suffix(".outro.joined.mp3")
    try:
        seg0 = segments or {}
        pitch_end = float(next(seg0[k] for k in ("pitch_end", "ask_end", "explain_end") if k in seg0))
        got = _subscribe_clip(voice_id, clip)
        if got is None:
            return None
        t_clip, _d = got
        have = _audio_duration(audio_path)
        beat = max(0.0, SUBSCRIBE_BEAT - max(0.0, have - pitch_end))     # beat counted from the last word
        _concat_with_gaps([audio_path, clip], [beat], 0.0, joined)
        offset = have + beat
        out_t = [(w, a + offset, b + offset) for w, a, b in t_clip]
        if _audio_duration(joined) < out_t[-1][2] - 0.05:
            raise RuntimeError("joined audio shorter than its parts")
        joined.replace(audio_path)
        seg = dict(segments)
        seg["outro_start"], seg["outro_end"] = out_t[0][1], out_t[-1][2]
        print(f"  tts: subscribe outro {seg['outro_start']:.1f}-{seg['outro_end']:.1f}s "
              f"({seg['outro_start'] - pitch_end:.2f}s after the last spoken part)")
        return list(timings) + out_t, seg
    except Exception as e:  # noqa: BLE001  the Short airs without it
        print(f"  tts: subscribe outro unavailable ({type(e).__name__}: {str(e)[:120]}): none this time")
        return None
    finally:
        clip.unlink(missing_ok=True)
        joined.unlink(missing_ok=True)


def synthesize_two_part(story: str, lesson: str, out_path: Path,
                        voice_id: str = None, lead_silence: float = 0.0,
                        read_beat: float | None = None, use_cache: bool = True) -> tuple:
    """Synthesize story + silence + lesson.

    Returns (out_path, word_timings, quote_appear_seconds) where
    quote_appear_seconds is when the story ends — the moment the quote should
    appear, because that is when the voice stops.

    Falls back to a single joined take if anything goes wrong: a slightly worse
    edit is always better than a failed post.
    """
    story, lesson = (story or "").strip(), (lesson or "").strip()
    cache_key = None
    if story and lesson:
        _beat = READ_BEAT if read_beat is None else max(0.0, float(read_beat))
        cache_key = voice_cache_key(voice_id, [story, lesson], [_beat], max(0.0, float(lead_silence)))
        if use_cache:
            hit = voice_cache_load(cache_key, out_path)
            if hit:
                return hit[0], hit[1], hit[2]
    if not story or not lesson:
        joined = f"{story} {lesson}".strip()
        path, timings = synthesize_voice(joined, out_path, voice_id=voice_id)
        return path, timings, 0.0

    # LEAD SILENCE (format F3, "the question"): the video opens on a question
    # in total silence before any voice arrives. In a feed engineered to be
    # loud, two seconds of nothing is the pattern interrupt — but it only works
    # if the silence is REAL, so it is baked into the audio track rather than
    # faked by delaying the render.
    lead = max(0.0, float(lead_silence))
    # The pause between the acts. The full READ_BEAT is for a quote read in
    # silence; when the voice reads the quote itself, a breath is enough.
    beat = READ_BEAT if read_beat is None else max(0.0, float(read_beat))

    tmp_story = out_path.with_suffix(".story.mp3")
    tmp_lesson = out_path.with_suffix(".lesson.mp3")
    try:
        _, story_timings = synthesize_voice(story, tmp_story, voice_id=voice_id)
        story_dur = _audio_duration(tmp_story)
        _, lesson_timings = synthesize_voice(lesson, tmp_lesson, voice_id=voice_id)

        # Concat with a real silence in the middle. adelay on the second part
        # keeps both segments at their natural pace — no time-stretching.
        proc.run(
            ["ffmpeg", "-y", "-loglevel", "error",
             "-i", str(tmp_story), "-i", str(tmp_lesson),
             "-filter_complex",
             f"[0:a]adelay={int(lead * 1000)}|{int(lead * 1000)},"
             f"apad=pad_dur={beat}[a0];[a0][1:a]concat=n=2:v=0:a=1[out]",
             "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k",
             str(out_path)],
            check=True, capture_output=True,
        )
        story_dur += lead          # the story now starts `lead` seconds in
        total = _audio_duration(out_path)
        if total < story_dur:                     # concat silently produced junk
            raise RuntimeError(f"joined audio {total:.1f}s shorter than story "
                               f"{story_dur:.1f}s")

        # Shift the lesson's word timings past the story and the reading beat so
        # captions/callouts still line up if they are ever switched back on.
        offset = story_dur + beat
        story_timings = [(w, st + lead, e + lead) for (w, st, e) in (story_timings or [])]
        timings = list(story_timings) + [
            (w, s + offset, e + offset) for (w, s, e) in (lesson_timings or [])
        ]
        print(f"  tts: two-part narration — story {story_dur:.1f}s, "
              f"read beat {beat:.1f}s, total {total:.1f}s "
              f"(quote appears at {story_dur:.1f}s)")
        if cache_key:
            voice_cache_save(cache_key, out_path, timings, story_dur)
        return out_path, timings, story_dur
    except Exception as e:  # noqa: BLE001
        print(f"  tts: two-part narration failed ({e}); falling back to one take",
              file=sys.stderr)
        joined = f"{story} {lesson}".strip()
        path, timings = synthesize_voice(joined, out_path, voice_id=voice_id)
        return path, timings, 0.0
    finally:
        tmp_story.unlink(missing_ok=True)
        tmp_lesson.unlink(missing_ok=True)
