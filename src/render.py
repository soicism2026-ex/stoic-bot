"""
Render a 1080x1920 vertical Reel with ffmpeg.

Composition:
  - a fresh, theme-matched background clip fetched from Pexels each day
    (backgrounds.fetch_background), darkened so text reads; falls back to a
    local clip in assets/backgrounds/ if Pexels is unavailable
  - the quote text (position + color grading rotate by date so days don't
    look identical), wrapped
  - the author attribution beneath
  - word-synced karaoke captions burned in across the lower-middle: 1-4 words
    at a time, the active word swept from soft white to amber as it is spoken
    (driven by the per-word timings from tts.synthesize_voice)
  - a slow Ken Burns push-in (zoompan) for subtle motion
  - a scroll-stopping hook card flashed over the first couple seconds, then faded
  - the ElevenLabs voiceover as the audio track, with a synthesized attention
    "whoosh" mixed under the opening so the start grabs the ear as well as the eye
  - output length = length of the voiceover
"""
import os
import json
import subprocess
import proc
import re
import textwrap
from pathlib import Path

from backgrounds import fetch_background
from airday import today as _air_day

ROOT = Path(__file__).resolve().parent.parent

# Primary font: sans-serif for hook and captions (punchy, modern energy).
FONT = os.environ.get("REEL_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")

# Quote font: serif for a classical / stone-inscription feel matching Stoic aesthetics.
# Falls back to FONT (DejaVu) if the liberation package isn't installed on the runner.
QUOTE_FONT = os.environ.get(
    "REEL_QUOTE_FONT",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
)
if not os.path.exists(QUOTE_FONT):
    import glob as _glob
    _serif = (_glob.glob("/usr/share/fonts/**/*Serif*Bold*.ttf", recursive=True)
              + _glob.glob("/usr/share/fonts/**/*serif*bold*.ttf", recursive=True))
    QUOTE_FONT = _serif[0] if _serif else FONT

# Color palette — all env-overridable.
QUOTE_COLOR  = os.environ.get("REEL_QUOTE_COLOR",  "0xF0E6C8")  # warm parchment
AUTHOR_COLOR = os.environ.get("REEL_AUTHOR_COLOR", "0xC9A055")  # antique bronze/gold
DIVIDER_COLOR = os.environ.get("REEL_DIVIDER_COLOR", "0xA08040") # darker bronze for divider

# Karaoke caption controls (all optional, sensible defaults).
# ON by default: viewers want to read the narration in real time, and most
# Shorts are watched muted — synced captions are essential for retention.
# CAPTIONS OFF for the classic quote-card look. The owner's verdict on the
# published shorts (2026-08-07): "I don't even know what to read first, there's
# too much going on." He was right — the frame carried FIVE competing text
# layers at once: the mission counter, the karaoke caption, the quote, the
# author, and (in the player) YouTube's own auto-CC. Worse, the karaoke and the
# narration say the SAME WORDS, so the big yellow caption was duplicating the
# subtitle underneath it.
# RESTORED 2026-08-13, but scoped: captions now run during the STORY ONLY and
# stop the instant the quote appears (see the filter in _build_ass). That gives
# back the read-along the owner wanted without ever putting two competing texts
# on screen — which is what made it clutter the first time.
# caption_only styles (pov/challenge) force captions on for the whole video —
# there the captions ARE the video and no quote card is drawn.
CAPTIONS_ON = os.environ.get("REEL_CAPTIONS", "1") not in ("0", "false", "False")
CAPTIONS_ONLY = os.environ.get("REEL_CAPTIONS_ONLY", "0") not in ("0", "false", "False")
# Mission strapline ("DAY 64 · UNTIL DISCIPLINE IS COOL AGAIN"). Off by default
# — see the note at its draw site.
MISSION_ON = os.environ.get("REEL_MISSION", "0") not in ("0", "false", "False")
# Per-word bass "thud" under the captions. OFF by default — it fights the calm,
# low-cortisol vibe. Enable with REEL_WORD_CLICKS=1 if you want the punchy feel.
WORD_CLICKS_ON = os.environ.get("REEL_WORD_CLICKS", "0") not in ("0", "false", "False")
CAPTION_FONT = os.environ.get("REEL_CAPTION_FONT", "DejaVu Sans")
CAPTION_FONTSIZE = int(os.environ.get("REEL_CAPTION_FONTSIZE", "92"))
CAPTION_MARGINV = int(os.environ.get("REEL_CAPTION_MARGINV", "620"))

# Presentation style pack (set per content-format by daily_post):
#   classic      — quote card + author + bottom captions (the house look)
#   caption_only — NO quote card; big karaoke captions in the CENTRE of frame
#                  carry the words (modern viral clip style; b-roll is the star)
STYLE = os.environ.get("REEL_STYLE", "classic").strip() or "classic"
# Phone-fullscreen safe zone. iPhones are ~19.5:9 — narrower than 9:16 — so the
# Shorts player fills the screen HEIGHT and crops ~120px off EACH side of a
# 1080-wide frame. Text/brackets outside the central band get eaten (a hook
# rendered edge-to-edge showed as "EET WHAT COME" on device). Keep every
# overlay inside W - 2*SAFE_PX.
SAFE_PX = int(os.environ.get("REEL_SAFE_MARGIN", "130"))
CAPTION_MARGINL = int(os.environ.get("REEL_CAPTION_MARGINL", "150"))
CAPTION_MARGINR = int(os.environ.get("REEL_CAPTION_MARGINR", "150"))

# Flashing "callout" words — concrete nouns that pop up large mid-screen as
# they're spoken. Disabled by default: viewer feedback was that the flashing
# text is distracting and adds visual clutter. Re-enable with REEL_CALLOUTS=1.
CALLOUTS_ON = os.environ.get("REEL_CALLOUTS", "0") not in ("0", "false", "False")

# Hook controls — the scroll-stopping opener. A big text card flashes for the
# first few seconds and an attention "whoosh" sound is mixed under the start.
HOOK_TEXT_ON = os.environ.get("REEL_HOOK_TEXT", "1") not in ("0", "false", "False")
HOOK_SOUND_ON = os.environ.get("REEL_HOOK_SOUND", "1") not in ("0", "false", "False")
HOOK_HOLD = float(os.environ.get("REEL_HOOK_HOLD", "2.2"))      # seconds fully shown
# When the quote card fades in, in seconds. 0 = use the old hook-handoff timing.
# daily_post sets this to the end of the story narration so the quote appears
# exactly when the voice stops — see the three-act note at the fade site.
QUOTE_APPEAR = float(os.environ.get("REEL_QUOTE_APPEAR", "0"))
# ElevenLabs sound effects (src/sfx.py): an impact on the first frame and a
# whoosh into the quote. Off unless REEL_SFX=1; only owner-approved sounds air.
SFX_ON = os.environ.get("REEL_SFX", "0") not in ("0", "false", "False")
SFX_VOLUME = float(os.environ.get("REEL_SFX_VOLUME", "0.35"))
# The voice reads the quote (daily_post, owner 2026-09-24). The card then shows
# ONLY while it is spoken, word by word, instead of sitting on screen while
# the lesson is talked over it.
QUOTE_SPOKEN = os.environ.get("REEL_QUOTE_SPOKEN", "0") not in ("0", "", "false", "False")
HOOK_FONTSIZE = int(os.environ.get("REEL_HOOK_FONTSIZE", "94"))
# ALL CAPS and a 12-char wrap were built for 4-word hooks. A 20-word story
# hook wrapped that way renders as ELEVEN lines of shouting filling 63% of the
# frame — the opposite of the confessional register the stories are written in,
# and caps is grindset vocabulary in a channel trying to stop sounding like
# that. Both are now per-format, set by the truestory style pack.
HOOK_CAPS = os.environ.get("REEL_HOOK_CAPS", "1") not in ("0", "false", "False")
# Word-by-word follower on the hook. The whole line stays readable (so the eye
# can run ahead) while the spoken word lights up, which leads the reader
# through instead of flashing a wall at them. Driven by the REAL narration
# timings, so it cannot drift from the voice.
HOOK_FOLLOW = os.environ.get("REEL_HOOK_FOLLOW", "1") not in ("0", "false", "False")
HOOK_DIM = os.environ.get("REEL_HOOK_DIM", "0.45")   # alpha of unspoken words
# Font size for the hook's ASS karaoke line. Smaller than the drawtext hook
# because libass wraps within MarginL/R rather than auto-shrinking to fit.
HOOK_ASS_FS = int(os.environ.get("REEL_HOOK_ASS_FONTSIZE", "62"))
HOOK_WRAP = int(os.environ.get("REEL_HOOK_WRAP", "12"))
HOOK_COLOR = os.environ.get("REEL_HOOK_COLOR", "0xFFB830")      # warm amber/gold

# Extra darkening on top of the date-rotated grade. Set by the QA retry loop
# (scripts/daily_post.py) when a render fails on text contrast.
EXTRA_DARKEN = float(os.environ.get("REEL_EXTRA_DARKEN", "0"))
# Base grade brightness. -0.25 measured out at 12.8-21.5% mean luminance on
# real published videos, which reads as a black rectangle on a phone. Kept as
# the default so nothing else changes silently; the truestory pack lifts it.
BRIGHTNESS = float(os.environ.get("REEL_BRIGHTNESS", "-0.25"))
# Added to the VIDEO grade's brightness (render_reel). 0 on a first render;
# the "too dark" preflight retry raises it a step per attempt.
BRIGHTNESS_LIFT = float(os.environ.get("REEL_BRIGHTNESS_LIFT", "0"))

# Brightness added back when backgrounds are AI-GENERATED rather than stock.
# The _GRADES table darkens by 0.15-0.25 because stock footage is bright and
# flat; generated stills arrive dark and pre-graded, so the same darkening
# lands them in the mud.
# Raised 0.14 -> 0.22 after the owner saw the published shorts: still too dark.
# 0.22 roughly cancels the darkest grade preset (-0.25) rather than only half
# of it, so a generated still lands near its own exposure instead of two stops
# under it.
GEN_BRIGHT_LIFT = float(os.environ.get("REEL_GEN_BRIGHT_LIFT", "0.22"))


# ---------------------------------------------------------------------------
# CAMERA MOTION
#
# The old Ken Burns was ONE zoompan applied AFTER the six clips were concatted,
# so a 0.08 zoom was spread across the whole ~20s video — about 0.013 of zoom
# per 3s clip. That is invisible, which is precisely what the visual QA
# reported on 2026-08-07: "first four hook frames are virtually identical, no
# visual progression during the critical opening 1.5s". Backgrounds that are
# now GENERATED STILLS made it worse: a stock clip at least has its own
# internal movement, a still has none at all.
#
# Motion is now per clip, so every cut gets a full move, and the moves differ
# clip to clip so six shots do not read as one slow drift.
# ---------------------------------------------------------------------------
MOTION_ON = os.environ.get("REEL_MOTION", "1") not in ("0", "false", "False")
# Zoom travel within a single clip. 0.12 over ~3s is a real move but still
# unhurried — the channel is meditative, not frenetic.
MOTION_AMP = float(os.environ.get("REEL_MOTION_AMP", "0.12"))
# Pan travel as a fraction of frame size, for the drift moves.
MOTION_PAN = float(os.environ.get("REEL_MOTION_PAN", "0.05"))

# Ordered so consecutive clips never share a move. Index 0 is the hook, where
# a push-in is the strongest "something is happening" signal.
_MOVES = ["push", "driftl", "pull", "driftr", "rise", "push"]


def _ease(frames: int) -> str:
    """Smoothstep over the clip: t*t*(3-2t), clamped at 1.

    Linear motion reads as a mechanical slide; eased motion reads as a camera
    operator. ffmpeg expressions have no variables, so the normalised time term
    is inlined three times.
    """
    n = max(1, frames)
    t = f"min(on/{n},1)"
    return f"({t}*{t}*(3-2*{t}))"


def _ease_out(frames: int) -> str:
    """1-(1-t)^2 — fastest at the START, settling at the end.

    Smoothstep is the wrong curve for the HOOK. It eases IN, so the opening
    1.5s (the only part that decides whether anyone watches) gets the slowest
    part of the move: measured, a smoothstep push travelled 2.6% of its zoom in
    the first second, which is invisible. The visual QA scored pacing 3.5 and
    said "the candle flame barely moves" — that was this curve, not a missing
    one. Ease-out front-loads the movement instead.
    """
    n = max(1, frames)
    t = f"min(on/{n},1)"
    return f"(1-(1-{t})*(1-{t}))"


# The hook clip gets a bigger push than the rest. It is the only shot competing
# with a scroll, so it earns the strongest move in the video.
HOOK_MOTION_AMP = float(os.environ.get("REEL_HOOK_MOTION_AMP", "0.18"))


def _segment_durations(dur: float, n_bg: int) -> list:
    """How long each background clip stays on screen.

    Default: equal slices. A storyboard sets REEL_BG_SECONDS to its planned
    shot lengths (comma separated); they are scaled to fill `dur` exactly, so
    the plan keeps its PROPORTIONS — the long quote shot stays long, the match
    cut stays quick — whatever the real voiceover length turns out to be. A
    malformed or mismatched list is ignored rather than trusted.
    """
    raw = os.environ.get("REEL_BG_SECONDS", "").strip()
    if raw:
        try:
            plan = [float(x) for x in raw.split(",")]
            if len(plan) == n_bg and all(x > 0 for x in plan):
                k = dur / sum(plan)
                return [x * k for x in plan]
        except ValueError:
            pass
        print(f"  REEL_BG_SECONDS ignored (need {n_bg} positive numbers)")
    # The emotional look (REEL_FIRST_SHOT_SECONDS): the hook shot is the face,
    # and the second shot arrives by about 1.5 s; the rest share what is left.
    try:
        first = float(os.environ.get("REEL_FIRST_SHOT_SECONDS", "").strip() or 0)
    except ValueError:
        first = 0.0
    if n_bg > 1 and 0 < first < dur / n_bg:
        rest = (dur - first) / (n_bg - 1)
        return [first] + [rest] * (n_bg - 1)
    return [dur / n_bg] * n_bg


def _motion(clip_idx: int, frames: int) -> str:
    """zoompan for one clip: an eased move chosen by position in the sequence."""
    # Clip 0 is the hook: front-loaded motion and a bigger push.
    hook = clip_idx == 0
    s = _ease_out(frames) if hook else _ease(frames)
    amp = HOOK_MOTION_AMP if hook else MOTION_AMP
    move = _MOVES[clip_idx % len(_MOVES)]
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if move == "push":
        z, x, y = f"1+{amp}*{s}", cx, cy
    elif move == "pull":
        z, x, y = f"{1 + MOTION_AMP}-{MOTION_AMP}*{s}", cx, cy
    elif move == "driftl":
        z, x, y = f"1+{MOTION_AMP * 0.4}", f"{cx}-{MOTION_PAN}*iw*({s}-0.5)", cy
    elif move == "driftr":
        z, x, y = f"1+{MOTION_AMP * 0.4}", f"{cx}+{MOTION_PAN}*iw*({s}-0.5)", cy
    else:  # rise
        z, x, y = f"1+{MOTION_AMP * 0.4}", cx, f"{cy}-{MOTION_PAN}*ih*({s}-0.5)"
    return (f"zoompan=z='{z}':d=1:x='{x}':y='{y}':"
            f"s={W}x{H}:fps=30")


# ---------------------------------------------------------------------------
# ATMOSPHERE
#
# The single biggest trick for making a STILL read as footage: drifting haze
# and dust moving through the frame. The image underneath can be perfectly
# static and the shot still feels alive, because the eye tracks the particles.
# Generated at quarter resolution and heavily blurred — the blur hides the low
# resolution completely and keeps this cheap.
# ---------------------------------------------------------------------------
ATMOS_ON = os.environ.get("REEL_ATMOSPHERE", "1") not in ("0", "false", "False")
ATMOS_OPACITY = float(os.environ.get("REEL_ATMOSPHERE_OPACITY", "0.10"))


# SCREEN BLENDS ARE LUMA-ONLY. `blend=all_mode=screen` on a YUV frame screens
# the CHROMA planes too; they are centred on 128, so screening pushes U and V up
# together — which is magenta. Measured: a neutral grey (128,128,128) came out
# (204,126,216). Every short this channel ever rendered had its bloom and haze
# tinting the picture purple; Higgsfield's scene analysis of a published post
# described "a purplish-gray twilight sky" and "deep indigo to faint magenta".
# On a coloured frame it is worse: orange (192,96,32) came out PINK (235,80,123).
# c0 (luma) is screened; `c1_expr=A:c2_expr=A` keeps the base frame's own
# chroma — orange stays orange (207,109,47). NOTE: `c1_mode=normal` with
# `c1_opacity=0` does NOT do this (it came out grey); opacity 0 is ignored.

def _atmosphere_graph(src_label: str, out_label: str, dur: float) -> str:
    """Screen a slow-drifting haze layer over the graded footage."""
    return (
        f"color=c=black:s=540x960:r=30:d={dur:.2f}[atm0];"
        # allf=t re-rolls the noise every frame, which is what makes it DRIFT
        # rather than sit there as static grain.
        f"[atm0]noise=alls=100:allf=t+u,gblur=sigma=16,"
        f"eq=contrast=1.7:brightness=-0.15,"
        f"scale={W}:{H},format=yuv420p[atm];"
        f"[{src_label}][atm]blend=c1_expr=A:c2_expr=A:c0_mode=screen:"
        f"c0_opacity={ATMOS_OPACITY}[{out_label}]"
    )


def _generated_backgrounds_active() -> bool:
    """True when this render's backgrounds came from an image model.

    Asked at graph-build time rather than tracked per clip: generation is a
    whole-run switch, so either every slot is generated or the provider was
    never configured and all of them are stock.
    """
    # Storyboard shots (Wan / Kling) arrive graded and correctly exposed, like
    # the image-model stills this switch was written for. daily_post sets
    # REEL_BG_GENERATED=1 when a storyboard supplies the backgrounds.
    if os.environ.get("REEL_BG_GENERATED", "0") not in ("0", "", "false", "False"):
        return True
    try:
        import imagegen
        return imagegen.enabled()
    except Exception:  # noqa: BLE001
        return False

# ---------------------------------------------------------------------------
# Cinematic enhancement — pushes raw stock footage toward an After-Effects /
# Topaz "graded and finished" look entirely inside ffmpeg:
#   denoise (clean compression artefacts) → sharpen (Topaz-style crispness)
#   → contrast curve + grade → bloom/glow (highlights bleed softly) → film grain
#   → vignette + a thin gold frame with corner brackets.
# All tunable via env; disable the whole chain with REEL_ENHANCE=0 for fast debug.
# ---------------------------------------------------------------------------
ENHANCE_ON = os.environ.get("REEL_ENHANCE", "1") not in ("0", "false", "False")

# Denoise / sharpen — luma & chroma spatial+temporal denoise, then unsharp.
ENH_DENOISE = os.environ.get("REEL_DENOISE", "hqdn3d=2:1.5:3:2.5")
ENH_SHARPEN = os.environ.get("REEL_SHARPEN", "unsharp=5:5:0.8:5:5:0.0")
# Film grain strength (0 disables). Subtle by default — texture, not noise.
ENH_GRAIN = int(os.environ.get("REEL_GRAIN", "6"))
# Bloom/glow: blur a copy and screen it back over the base for a soft highlight
# bleed. Sigma = blur radius, brightness lift on the glow layer, screen opacity.
GLOW_SIGMA   = float(os.environ.get("REEL_GLOW_SIGMA", "22"))
GLOW_BRIGHT  = float(os.environ.get("REEL_GLOW_BRIGHT", "0.05"))
GLOW_OPACITY = float(os.environ.get("REEL_GLOW_OPACITY", "0.45"))

# Cinematic mode — teal-orange grade + warm halation + deeper vignette for a
# feature-film register. On by default; REEL_CINEMATIC=0 reverts to the plain
# grade.
CINEMATIC_ON = os.environ.get("REEL_CINEMATIC", "1") not in ("0", "false", "False")

# Encode quality — "all-in": slow preset + low CRF for a near-master 1080p Short.
# ENCODE SETTINGS — measured 2026-09-19 at PRODUCTION settings, on the same
# graph the pipeline actually renders (52s, 1080x1920, 12 inputs, grade +
# atmosphere + text). This is the benchmark I should have run the first time.
#
#   preset   crf   render     file     SSIM vs crf16
#   slower   16    747.5s   573 MB     —      (what shipped until today)
#   medium   18    237.4s   264 MB     0.938
#   fast     20    181.6s    69 MB     0.920
#
# The clip count is NOT the cost: 4 clips took 729.1s against 12 clips at
# 747.5s. The PRESET is the whole bill.
#
# `slower`/16 was costing 3.1x the render time for output YouTube re-encodes
# on arrival and throws away. Worse, it broke the retry logic: at 747s a
# render, only TWO attempts fit inside POST_BUDGET_SECONDS, so the five-attempt
# self-healing loop was a two-attempt loop — and it ran the encode right up
# against its deadline, which is what took the channel down for two days.
#
# The SSIM figures look low for "indistinguishable", and that is an artefact of
# the film-grain filter: grain is random noise that differs between encodes, and
# SSIM punishes that mismatch even when nothing is perceptibly different. Frames
# were compared through the iPhone crop before this changed; text, grade and
# vignette are identical.
#
# Revert with REEL_X264_PRESET=slower REEL_CRF=16 — no code change needed.
X264_PRESET = os.environ.get("REEL_X264_PRESET", "medium")
X264_CRF    = os.environ.get("REEL_CRF", "18")

# Thin gold frame + corner brackets (the "premium" border).
FRAME_ON     = os.environ.get("REEL_FRAME", "1") not in ("0", "false", "False")
FRAME_COLOR  = os.environ.get("REEL_FRAME_COLOR", "0xC9A055")

# Hook sound preset — read from env, then data/hook_preset file, then default.
# Updated weekly by scripts/update_hook_sound.py.
# Presets: meditative | bass_impact | cinematic | whoosh | minimal
_HOOK_PRESET_FILE = ROOT / "data" / "hook_preset"
def _read_hook_preset() -> str:
    p = os.environ.get("REEL_HOOK_SOUND_PRESET", "").strip()
    if not p and _HOOK_PRESET_FILE.exists():
        p = _HOOK_PRESET_FILE.read_text(encoding="utf-8").strip()
    valid = ("meditative", "bass_impact", "cinematic", "whoosh", "minimal")
    return p if p in valid else "meditative"

W, H = 1080, 1920

# Background music volume (0.0-1.0).  Overridable; read at call time.
def _music_volume() -> float:
    try:
        return float(os.environ.get("MUSIC_VOLUME", "0.07"))
    except ValueError:
        return 0.07


def _audio_duration(audio_path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(audio_path),
    ])
    return float(json.loads(out)["format"]["duration"])


def _make_hook_sound(out_path: Path, dur: float = 1.3) -> Path:
    """Synthesize a hook attention sound entirely from ffmpeg lavfi sources.

    Preset selected by _read_hook_preset() (env → data/hook_preset file → default).

    meditative   — singing-bowl tone bed: warm fundamental + overtones, slow swell,
                   shimmer from detuning, reverb tail. Runs ~5s softly under the
                   whole intro for contemplative gravitas (default, on-brand).
    bass_impact  — sub-bass punch + transient snap; modern motivation/hype energy.
    cinematic    — orchestral harmonic swell → dramatic hit; serious/philosophical.
    whoosh       — original pink-noise swell + low sine; broadly neutral.
    minimal      — clean struck tone + overtone; calm/educational aesthetic.
    """
    preset = _read_hook_preset()

    if preset == "meditative":
        # A singing-bowl bed: a warm fundamental plus an inharmonic overtone set
        # (the ~2.7x partial gives bowls their characteristic shimmer). A second
        # tone detuned by ~1.3 Hz beats slowly against the fundamental for a
        # living, breathing shimmer. Each partial swells in then releases over
        # the full duration (triangle envelope via min(rise, fall)). A gentle
        # echo adds air/space, and a soft limiter tames the sum.
        dur = max(dur, 5.0)

        def _bed(freq, amp, attack):
            fall = dur - attack
            return (
                f"sine=frequency={freq}:duration={dur},"
                f"volume='min(t/{attack:.2f},max(0,1-(t-{attack:.2f})/{fall:.2f}))*{amp}'"
                ":eval=frame"
            )

        f0    = _bed(174.0, 1.00, 0.9)    # fundamental (F3, calming)
        f0b   = _bed(175.3, 0.70, 1.0)    # detuned partner → slow ~1.3 Hz beating
        octv  = _bed(348.0, 0.55, 1.1)    # octave warmth
        part  = _bed(470.0, 0.26, 1.3)    # ~2.7x bowl partial (shimmer)
        high  = _bed(587.0, 0.13, 1.5)    # faint upper sparkle
        fc = (
            f"{f0}[a];{f0b}[b];{octv}[c];{part}[d];{high}[e];"
            "[a][b][c][d][e]amix=inputs=5:duration=longest,"
            "aecho=0.8:0.85:55|95:0.30|0.20,"
            f"afade=t=out:st={dur-0.8:.3f}:d=0.8,volume=1.8,alimiter=limit=0.9"
        )

    elif preset == "cinematic":
        h1 = f"sine=frequency=65:duration={dur},volume='min(1,t/0.8)*0.45':eval=frame"
        h2 = f"sine=frequency=130:duration={dur},volume='min(0.9,t/0.6)*0.3':eval=frame"
        h3 = f"sine=frequency=195:duration={dur},volume='min(0.7,t/0.45)*0.18':eval=frame"
        texture = (
            f"anoisesrc=d={dur}:c=pink:a=0.35,"
            "bandpass=f=800:width_type=h:w=1600,"
            f"volume='min(0.4,t/0.9)':eval=frame"
        )
        hit = (
            f"sine=frequency=52:duration={dur},"
            f"volume='if(lt(t,0.02),t/0.02,max(0,1-(t-0.02)/0.65))':eval=frame"
        )
        fc = (
            f"{h1}[h1];{h2}[h2];{h3}[h3];{texture}[tx];{hit}[ht];"
            "[h1][h2][h3][tx][ht]amix=inputs=5:duration=longest,"
            f"afade=t=out:st={dur-0.3:.3f}:d=0.3,volume=2.4,alimiter=limit=0.95"
        )

    elif preset == "minimal":
        tone = (
            f"sine=frequency=880:duration={dur},"
            f"volume='if(lt(t,0.008),t/0.008,exp(-t*3.5))':eval=frame"
        )
        overtone = (
            f"sine=frequency=1760:duration={dur},"
            f"volume='if(lt(t,0.008),t/0.008,exp(-t*5.0))*0.28':eval=frame"
        )
        fc = (
            f"{tone}[t1];{overtone}[t2];"
            "[t1][t2]amix=inputs=2:duration=longest,"
            f"afade=t=out:st={dur-0.3:.3f}:d=0.3,volume=2.0,alimiter=limit=0.95"
        )

    elif preset == "whoosh":
        swell = (
            f"anoisesrc=d={dur}:c=pink:a=0.6,"
            "highpass=f=350,lowpass=f=6500,"
            f"volume='min(1,t/0.55)*max(0,1-(t-0.55)/{dur - 0.55:.3f})':eval=frame"
        )
        impact = (
            f"sine=frequency=85:duration={dur},"
            "volume='max(0,1-t/0.9)':eval=frame"
        )
        fc = (
            f"{swell}[wh];{impact}[im];"
            "[wh][im]amix=inputs=2:duration=longest,"
            f"afade=t=out:st={dur - 0.3:.3f}:d=0.3,volume=1.6"
        )

    else:  # "bass_impact" — default; most prevalent in viral motivation Shorts
        sweep = (
            f"anoisesrc=d={dur}:c=pink:a=0.65,"
            "bandpass=f=1200:width_type=h:w=2000,"
            f"volume='min(1,t/0.5)*max(0,1-(t-0.5)/0.2)':eval=frame"
        )
        bass = (
            f"sine=frequency=58:duration={dur},"
            f"volume='if(lt(t,0.04),t/0.04,max(0,1-(t-0.04)/0.72))':eval=frame"
        )
        snap = (
            f"anoisesrc=d={dur}:c=white:a=1.0,"
            "highpass=f=6000,lowpass=f=18000,"
            "volume='max(0,1.0-t/0.05)':eval=frame"
        )
        mid = (
            f"sine=frequency=116:duration={dur},"
            f"volume='if(lt(t,0.03),t/0.03,max(0,1-(t-0.03)/0.5))*0.35':eval=frame"
        )
        fc = (
            f"{sweep}[sw];{bass}[bs];{snap}[sn];{mid}[md];"
            "[sw][bs][sn][md]amix=inputs=4:duration=longest,"
            f"afade=t=out:st={dur-0.25:.3f}:d=0.25,volume=2.2,alimiter=limit=0.95"
        )

    proc.run(
        ["ffmpeg", "-y", "-filter_complex", fc, "-ar", "44100", "-ac", "2",
         str(out_path)],
        check=True, capture_output=True,
    )
    return out_path


def _mix_intro_sound(voice_path: Path, hook_path: Path, out_path: Path) -> Path:
    """Overlay the hook sound under the very start of the voiceover.

    Keeps the output as long as the voiceover (`duration=first`); the hook simply
    stops contributing once it ends. The voice stays dominant so the opening
    words remain clear. Returns the mixed audio path.
    """
    fc = (
        "[0:a]volume=1.0[v];[1:a]volume=0.8[h];"
        "[v][h]amix=inputs=2:duration=first:dropout_transition=0,"
        # restore the loudness amix's averaging removed, then hard-cap so the
        # overlap of a loud word and the whoosh can never clip.
        "volume=1.9,alimiter=limit=0.95[a]"
    )
    proc.run(
        ["ffmpeg", "-y", "-i", str(voice_path), "-i", str(hook_path),
         "-filter_complex", fc, "-map", "[a]",
         "-c:a", "aac", "-b:a", "192k", str(out_path)],
        check=True, capture_output=True,
    )
    return out_path


def _make_sfx_track(cues: list, dur: float, out_path: Path) -> Path | None:
    """One stereo track, `dur` seconds long, with each (sound, start second)
    cue in place. None when there is nothing to place."""
    if not cues:
        return None
    inputs, parts = [], []
    for i, (path, start) in enumerate(cues):
        inputs += ["-i", str(path)]
        ms = max(0, int(round(start * 1000)))
        parts.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[s{i}]")
    joined = "".join(f"[s{i}]" for i in range(len(cues)))
    mix = (f"{joined}amix=inputs={len(cues)}:duration=longest:normalize=0," if len(cues) > 1
           else f"{joined}anull,")
    fc = ";".join(parts) + f";{mix}apad,atrim=0:{dur:.2f}[a]"
    proc.run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[a]",
              "-ar", "44100", "-ac", "2", str(out_path)],
             check=True, capture_output=True)
    return out_path


def _make_word_click_track(word_timings: list, dur: float, out_path: Path) -> Path:
    """Write a WAV with a bass-thud impact at every word onset.

    Uses only stdlib (wave + struct + math) — no numpy or scipy required.
    The thuds are kept short (60ms) and soft so they feel like a subliminal
    "punch" under the caption rather than a distracting noise.
    """
    import wave, struct, math

    SR = 44100
    n_samples = int((dur + 0.5) * SR)
    track = [0.0] * n_samples

    # Short bass thud: 65 Hz fundamental + 130 Hz warmth + 2.2 kHz snap transient
    thud_n = int(0.06 * SR)
    thud = []
    for i in range(thud_n):
        t = i / SR
        env = math.exp(-t * 50)
        val = (
            math.sin(2 * math.pi * 65   * t) * env * 0.55 +
            math.sin(2 * math.pi * 130  * t) * env * 0.22 +
            math.sin(2 * math.pi * 2200 * t) * math.exp(-t * 280) * 0.10
        )
        thud.append(val)

    for _, word_start, _ in word_timings:
        onset = int(word_start * SR)
        for i, v in enumerate(thud):
            idx = onset + i
            if idx < n_samples:
                track[idx] = max(-1.0, min(1.0, track[idx] + v))

    with wave.open(str(out_path), "w") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(b"".join(
            struct.pack("<hh", int(v * 32767), int(v * 32767))
            for v in track
        ))
    return out_path


def _mix_word_clicks(voice_path: Path, click_path: Path, out_path: Path) -> Path:
    """Blend per-word impact thuds under the voice at low volume."""
    fc = (
        "[0:a]volume=1.0[v];[1:a]volume=0.22[c];"
        "[v][c]amix=inputs=2:duration=first:dropout_transition=0,"
        "volume=1.3,alimiter=limit=0.95[a]"
    )
    proc.run(
        ["ffmpeg", "-y", "-i", str(voice_path), "-i", str(click_path),
         "-filter_complex", fc, "-map", "[a]",
         "-c:a", "aac", "-b:a", "192k", str(out_path)],
        check=True, capture_output=True,
    )
    return out_path


def _escape(text: str) -> str:
    # escape for ffmpeg drawtext
    return (text.replace("\\", "\\\\").replace(":", "\\:")
                .replace("'", "’").replace("%", "\\%"))


def _escape_filter_path(p: Path) -> str:
    # escape a path for use inside an ffmpeg filter argument
    s = str(p)
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


# Color-grade presets rotated by date (brightness, saturation, contrast).
_GRADES = [
    (-0.18, 0.90, 1.00),
    (-0.22, 0.75, 1.08),
    (-0.15, 1.05, 1.04),
    (-0.25, 0.85, 1.12),
]


def _ass_time(t: float) -> str:
    """Seconds -> ASS H:MM:SS.cc (centiseconds)."""
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def _group_lines(word_timings: list, max_words: int = 2, pause: float = 0.55) -> list:
    """Group (word, start, end) into caption lines of 1-max_words words.

    Breaks on: reaching max_words, a silence gap > `pause` before the next word,
    or sentence-ending punctuation. Each returned line is a list of timings.
    """
    lines = []
    cur = []
    for i, wt in enumerate(word_timings):
        cur.append(wt)
        word = wt[0]
        end = wt[2]
        nxt_start = word_timings[i + 1][1] if i + 1 < len(word_timings) else None
        gap = (nxt_start - end) if nxt_start is not None else 0.0
        ends_sentence = word.rstrip()[-1:] in ".!?…:;" if word.strip() else False
        if len(cur) >= max_words or gap > pause or ends_sentence:
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    return lines


def _hook_word_times(hook_text: str, timings: list) -> list:
    """Match the hook's words to the front of the narration timings.

    The hook is spoken first (daily_post builds act1 as hook + story), so
    its words are the opening run of word_timings. Matching by normalised
    text rather than by count means a TTS engine that splits or merges a
    token cannot silently shift the whole follower.
    """
    if not timings:
        return []
    def norm(w):
        return re.sub(r"[^a-z0-9]", "", str(w).lower())
    want = [norm(w) for w in hook_text.split() if norm(w)]
    out, ti = [], 0
    for w in want:
        while ti < len(timings) and norm(timings[ti][0]) != w:
            ti += 1
        if ti >= len(timings):
            return []          # no clean match — fall back to a static hook
        out.append(float(timings[ti][1]))
        ti += 1
    return out


def _phrase_times(text: str, timings: list, after: float = 0.0) -> list:
    """(start, end) for each word of `text`, matched in the narration at or
    after `after`. Bounded: the phrase must begin within the first few words
    after that point, so a word that recurs later in the lesson cannot drag the
    match (the hook matcher's known weakness). [] if there is no clean match."""
    def norm(w):
        return re.sub(r"[^a-z0-9]", "", str(w).lower())
    want = [norm(w) for w in text.split() if norm(w)]
    sub = [t for t in (timings or []) if float(t[1]) >= after - 0.05]
    if not want or not sub:
        return []
    for first in range(min(3, len(sub))):
        if norm(sub[first][0]) != want[0]:
            continue
        out, ti = [], first
        for w in want:
            gap = 0
            # allow at most two stray tokens (a TTS that splits "thyself," into
            # two boundaries) between consecutive words of the phrase
            while ti < len(sub) and norm(sub[ti][0]) != w and gap < 2:
                ti += 1
                gap += 1
            if ti >= len(sub) or norm(sub[ti][0]) != w:
                break
            out.append((float(sub[ti][1]), float(sub[ti][2])))
            ti += 1
        if len(out) == len(want):
            return out
    return []


def _explain_plan(word_timings: list, quote_end: float) -> dict | None:
    """The explained format's timing, found in the narration after the quote:
    {"words", "times", "red", "card_start"}, or None (today's format) when
    REEL_EXPLAIN_TEXT / REEL_PITCH_TEXT are unset or their words are not
    found where they should be: a plain Short beats a broken one."""
    if not EXPLAIN_TEXT:
        return None
    words = EXPLAIN_TEXT.split()
    times = _phrase_times(EXPLAIN_TEXT, word_timings, quote_end + 0.05)
    if not times or len(times) != len(words):
        print("  explanation: words not found in narration — today's format")
        return None
    pitch = []
    if PITCH_TEXT:
        pitch = _phrase_times(PITCH_TEXT, word_timings, times[-1][1] + 0.02)
        if not pitch:
            print("  pitch: words not found in narration — today's format")
            return None
        print(f"  explanation {times[0][0]:.1f}s -> {times[-1][1]:.1f}s, pitch from {pitch[0][0]:.1f}s")
    else:
        print(f"  explanation {times[0][0]:.1f}s -> {times[-1][1]:.1f}s, no pitch (the shorter ending)")
    plan = {"words": words, "times": times, "red": EXPLAIN_RED,
            "card_start": max(0.0, pitch[0][0] - 0.1) if pitch else None}
    if SUBSCRIBE_TEXT:
        out = _phrase_times(SUBSCRIBE_TEXT, word_timings, (pitch[-1][1] if pitch else times[-1][1]) + 0.02)
        if out and len(out) == len(SUBSCRIBE_TEXT.split()):
            plan["outro"] = {"words": SUBSCRIBE_TEXT.split(), "times": out}
            print(f"  subscribe outro {out[0][0]:.1f}s -> {out[-1][1]:.1f}s")
        else:
            print("  subscribe outro: words not found in narration — none")
    return plan


def _third_plan(word_timings: list, hook: str, video_end: float) -> dict | None:
    """The third Short's timing: every part of REEL_THIRD_PLAN found, in order,
    in the narration after the hook, as {"items": [...for edit_type.third_events],
    "outro": {...} or None}; None (a plain Short) when any part is not found
    where it should be: a plain Short beats a broken one."""
    try:
        spec = json.loads(THIRD_PLAN)
    except ValueError:
        return None
    if not isinstance(spec, list) or not spec or not word_timings:
        return None
    n_hook = len(hook.split())
    if len(word_timings) <= n_hook:
        return None
    cursor = float(word_timings[n_hook - 1][2]) if n_hook else 0.0
    found = []          # (spec item, word times, first on-screen moment, last word end)
    for it in spec:
        lead_t = []
        if it.get("lead"):            # "One." before a list's quote, or before a five-rules rule
            lead_t = _phrase_times(it["lead"], word_timings, cursor + 0.0)
            if not lead_t:
                print(f"  third: '{it['lead']}' not found in narration - plain Short")
                return None
            cursor = lead_t[-1][1] + 0.02
        text = it["quote"] if it.get("t") == "q" else it.get("text", "")
        times = _phrase_times(text, word_timings, cursor)
        if not times or len(times) != len(text.split()):
            print(f"  third: '{text[:40]}...' not found in narration - plain Short")
            return None
        cursor = times[-1][1] + 0.02
        found.append((it, times, (lead_t[0][0] - 0.15) if lead_t else times[0][0], times[-1][1]))
    outro = None
    if SUBSCRIBE_TEXT:
        out = _phrase_times(SUBSCRIBE_TEXT, word_timings, cursor)
        if out and len(out) == len(SUBSCRIBE_TEXT.split()):
            outro = {"words": SUBSCRIBE_TEXT.split(), "times": out}
            print(f"  subscribe outro {out[0][0]:.1f}s -> {out[-1][1]:.1f}s")
        else:
            print("  subscribe outro: words not found in narration - none")
    import edit_type
    stop = (edit_type.outro_start(outro["times"]) - 0.05) if outro else video_end
    if LOOP_BACK and not outro and video_end > 3.0:
        # The style lab's one-punch loop (src/style_lab.py): the quote clears a beat before the
        # last frame, so the end is the hook's picture and the video cuts cleanly back into it.
        stop = video_end - LOOP_BACK_CLEAR
    items, shown = [], {}
    for k, (it, times, first, last) in enumerate(found):
        nxt = found[k + 1][2] - 0.05 if k + 1 < len(found) else stop
        n = it.get("n") or ""
        if it.get("t") == "q":
            hide = min(max(last + 0.3, nxt - 0.05), stop)
            items.append({"kind": "quote", "quote": it["quote"], "author": it.get("author", ""),
                          "source": it.get("source", ""), "emphasis": it.get("gold", ""),
                          "times": times, "numbered": bool(n), "start": first, "end": hide})
        elif it.get("t") == "r":
            # a five-rules rule: big from its number on, gone as its quote's block comes in
            items.append({"kind": "rule", "text": it["text"], "red": it.get("red") or "", "times": times,
                          "start": max(0.0, first), "end": max(min(nxt - 0.25, stop), times[-1][0] + 0.2)})
        else:
            items.append({"kind": "caption", "words": it["text"].split(), "times": times,
                          "red": it.get("red") or [], "numbered": bool(n),
                          "end": max(min(nxt, stop), last + 0.05)})
        if n:            # a numeral shows from its item's first moment to its last item's end
            shown.setdefault(n, [first, 0.0])[1] = items[-1]["end"]
    for n, (a, b) in shown.items():
        items.append({"kind": "numeral", "text": n, "start": max(0.0, a), "end": b})
    print(f"  third: {len(found)} parts timed, {len(shown)} numerals")
    return {"items": items, "outro": outro}


def _quote_karaoke_event(quote: str, author: str, times: list, hide: float) -> str:
    """The spoken quote as one ASS line that fills word by word, with the
    author credit underneath at full strength from the start."""
    words = quote.split()
    if not words or len(times) != len(words):
        return ""
    parts = []
    for i, w in enumerate(words):
        nxt = times[i + 1][0] if i + 1 < len(times) else times[-1][1]
        cs = max(1, int(round((nxt - times[i][0]) * 100)))
        parts.append(f"{{\\k{cs}}}{_ass_escape(w)} ")
    # \2a&H00& too: the style's dim SecondaryColour carries 60% alpha, and
    # without resetting it the credit waited, dimmed, for the last word.
    credit = (f"\\N{{\\r}}{{\\fs40\\1c{AUTHOR_ASS}\\2c{AUTHOR_ASS}\\2a&H00&\\bord2}}"
              f"— {_ass_escape(author.upper())}")
    start = max(0.0, times[0][0] - 0.3)
    return (f"Dialogue: 1,{_ass_time(start)},{_ass_time(hide)},"
            f"Quote,,0,0,0,,{{\\fad(220,260)}}" + "".join(parts).rstrip() + credit)


def _hook_karaoke_events(hook: str, word_starts: list, hold: float) -> str:
    r"""One centred ASS line for the hook, filling word by word as it is spoken.

    ASS \k karaoke is the right tool: libass measures the proportional font,
    centres the block and wraps it. Doing this with per-word drawtext meant
    guessing each word's pixel width from a fixed character ratio, and the
    spacing visibly drifted across the line.

    Unsung words sit at SecondaryColour (dim but readable, so the eye can run
    ahead); each word flips to PrimaryColour on its spoken beat, which leads the
    reader through instead of flashing the whole line at once.
    """
    words = hook.split()
    if not words or not word_starts or len(word_starts) != len(words):
        return ""
    parts = []
    for i, w in enumerate(words):
        nxt = word_starts[i + 1] if i + 1 < len(word_starts) else hold
        cs = max(1, int(round((nxt - word_starts[i]) * 100)))   # centiseconds
        parts.append(f"{{\\k{cs}}}{_ass_escape(w)} ")
    # Edits show the hook from the very first frame (REEL_HOOK_FROM_START):
    # the swipe decision is made in under a second, and the edit's lead-in
    # used to leave ~1s of picture with nothing to read (preflight warned
    # "opening frame has almost no text" on every edit). The words still
    # light up as they are spoken.
    fill_from = max(0.0, word_starts[0] - 0.25)
    start = 0.0 if HOOK_FROM_START else fill_from
    # \k fills count from the start of the line, so a line shown early needs a
    # silent lead syllable or every word would light up before it is spoken.
    lead = int(round((fill_from - start) * 100))
    if lead > 0:
        parts.insert(0, f"{{\\k{lead}}}")
    # Ends AT `hold`, not 0.4s after: hold is now the moment the captions take
    # over, and any linger would put both texts on screen together again.
    # From frame 0 there is nothing to fade in from: a 180ms fade left the
    # very first frame blank (measured on the 2026-10-19 preview).
    fade_in = 0 if HOOK_FROM_START else 180
    return (f"Dialogue: 0,{_ass_time(start)},{_ass_time(hold)},"
            f"Hook,,0,0,0,,{{\\fad({fade_in},320)}}" + "".join(parts).rstrip())


# Side margin for the hook line. iPhones crop ~120px off EACH side of a 9:16
# Short; at the old 90px the line was wrapped wider than what a phone shows,
# and "Dreading tomorrow's people" rendered as "reading tomorrow's peopl".
# 160 = the 120px crop + a 40px breathing edge, so libass wraps inside what
# the viewer actually sees.
HOOK_MARGIN = int(os.environ.get("REEL_HOOK_MARGIN", "160"))
HOOK_FROM_START = os.environ.get("REEL_HOOK_FROM_START", "0") not in ("0", "", "false", "False")
# THE TYPE. REEL_TYPE "" or "classic" = the type above, byte for byte
# (tests/test_type_classic_golden.py); "v2" = Callimachus's type for edits
# (src/edit_type.py, owner 2026-11-10 "Deploy agents to design higher quality
# videos"): Anton hook legible on frame 0 with the spoken word turning gold,
# a Cormorant Garamond quote sized to its length, the author in Cinzel
# capitals, a watermark, text to the last frame. Its knobs, read only in v2:
# REEL_HOOK_EMPHASIS (words gold from frame 0), REEL_QUOTE_EMPHASIS
# ("arrogance|let it go": gold italic), REEL_QUOTE_SOURCE ("Meditations 8.33"
# under the author), REEL_WATERMARK (unset = "@forged.in.stoicism", "" = off).
TYPE_V2 = os.environ.get("REEL_TYPE", "").strip().lower() == "v2"
HOOK_EMPHASIS = os.environ.get("REEL_HOOK_EMPHASIS", "")
QUOTE_EMPHASIS = os.environ.get("REEL_QUOTE_EMPHASIS", "")
QUOTE_SOURCE = os.environ.get("REEL_QUOTE_SOURCE", "").strip()
# REEL_END_CARD="TITLE|line|line" (src/journal_cta.py): a closing card over the
# last REEL_END_CARD_SECONDS; the quote steps aside for it. Off when unset.
END_CARD = os.environ.get("REEL_END_CARD", "").strip()
END_CARD_ACCENT = os.environ.get("REEL_END_CARD_ACCENT", "").strip()
END_CARD_SECONDS = float(os.environ.get("REEL_END_CARD_SECONDS", "2.5") or 2.5)
# The explained format (owner 2026-11-29; daily_post sets these only when the
# switch is on and the quote has `explain`): the plain-English explanation as
# karaoke captions after the quote, red words from REEL_EXPLAIN_RED (comma
# separated), and the journal card from the moment the pitch line starts.
EXPLAIN_TEXT = os.environ.get("REEL_EXPLAIN_TEXT", "").strip()
EXPLAIN_RED = [w.strip() for w in os.environ.get("REEL_EXPLAIN_RED", "").split(",") if w.strip()]
PITCH_TEXT = os.environ.get("REEL_PITCH_TEXT", "").strip()
# The subscribe outro's words (set by daily_post only when the voice has them).
SUBSCRIBE_TEXT = os.environ.get("REEL_SUBSCRIBE_TEXT", "").strip()
# The third Short's formats (src/third_slot.py, decisions 2026-12-16): the
# order of what is on screen as JSON, e.g. a list's [{"t": "q", "lead": "One.",
# "n": "1", "quote", "author", "source"}, {"t": "c", "text": <its line>, "n": "1"}].
THIRD_PLAN = os.environ.get("REEL_THIRD_PLAN", "").strip()
LOOP_BACK = os.environ.get("REEL_LOOP_BACK", "").strip() == "1"
LOOP_BACK_CLEAR = 0.45
WATERMARK = os.environ.get("REEL_WATERMARK")
# The thumbnail is made after the render, once daily_post has put the style
# pack's env back; v2 matches the video's black-and-white look from here.
MONO_AT_LOAD = os.environ.get("REEL_MONO", "0") not in ("0", "", "false", "False")
# Spoken-quote line: the quote card's serif, top-anchored about a third of the
# way down where the static card used to sit.
# Music ducking under the voice (see the music mix). ratio 1 disables it.
# Measured with a -17 dB voice: ratio 1.6 lowers the music ~8 dB under words
# (2 -> 10 dB, 3 -> 13 dB, 8 -> 17 dB, which buries it).
DUCK_THRESHOLD = float(os.environ.get("REEL_DUCK_THRESHOLD", "0.02"))
DUCK_RATIO = float(os.environ.get("REEL_DUCK_RATIO", "1.6"))
CLIP_LEAD_SKIP = float(os.environ.get("REEL_CLIP_LEAD_SKIP", "1.0"))
QUOTE_ASS_FONT = os.environ.get("REEL_QUOTE_ASS_FONT", "Liberation Serif")
QUOTE_ASS_FS = int(os.environ.get("REEL_QUOTE_ASS_FS", "70"))
QUOTE_ASS_MARGINV = int(os.environ.get("REEL_QUOTE_ASS_MARGINV", "470"))


def _hex_to_ass(hex_rgb: str, alpha: str = "00") -> str:
    """0xRRGGBB -> ASS &HAABBGGRR."""
    h = hex_rgb.replace("0x", "").replace("#", "").rjust(6, "0")[-6:]
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


AUTHOR_ASS = _hex_to_ass(AUTHOR_COLOR)


def _build_ass(word_timings: list, out_path: Path,
               hook: str = "", hook_starts: list = None,
               hook_hold: float = 0.0, captions_from: float = 0.0,
               quote: str = "", author: str = "", quote_times: list = None,
               quote_hide: float = 0.0, quote_from: float = None,
               video_end: float = 0.0, band_plan: list = None,
               explain: dict = None, third: dict = None) -> Path:
    """Write a .ass subtitle file with impactful 2-word karaoke captions.

    2 words at a time gives a natural reading rhythm without the chaotic
    single-word flash. Each chunk is guaranteed at least 600ms on screen so
    fast speech still reads clearly. Chunks never overlap — end is clamped to
    just before the next chunk starts. Style: white text, thick black outline,
    gold shadow — premium Stoic brand.  All caps for impact.
    """
    lines = _group_lines(word_timings, max_words=2)

    # ASS colors: &HAABBGGRR
    # White: &H00FFFFFF  Black outline: &H00000000  Gold shadow #FFB830: &H0030B8FF
    primary = "&H00FFFFFF"
    outline = "&H00000000"
    shadow  = "&H0030B8FF"
    # Unsung hook words: same white at ~40% alpha (ASS alpha is inverted —
    # &H99 is mostly transparent). Readable enough to run ahead, dim enough
    # that the spoken word clearly leads.
    hook_dim = "&H99FFFFFF"
    # Spoken quote: parchment when said, the same parchment dimmed before.
    quote_on = _hex_to_ass(QUOTE_COLOR)
    quote_dim = _hex_to_ass(QUOTE_COLOR, "99")

    # caption_only style: captions ARE the show — centre of frame (ASS
    # alignment 5 = middle-centre), ~35% larger, same pop animation.
    if STYLE == "caption_only":
        cap_align, cap_fs, cap_marginv = 5, int(CAPTION_FONTSIZE * 1.35), 0
    else:
        cap_align, cap_fs, cap_marginv = 2, CAPTION_FONTSIZE, CAPTION_MARGINV

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,{CAPTION_FONT},{cap_fs},{primary},{primary},{outline},{shadow},-1,0,0,0,100,100,3,0,1,6,4,{cap_align},{CAPTION_MARGINL},{CAPTION_MARGINR},{cap_marginv},1
Style: Hook,{CAPTION_FONT},{HOOK_ASS_FS},{primary},{hook_dim},{outline},{outline},-1,0,0,0,100,100,2,0,1,6,3,5,{HOOK_MARGIN},{HOOK_MARGIN},0,1
Style: Quote,{QUOTE_ASS_FONT},{QUOTE_ASS_FS},{quote_on},{quote_dim},{outline},{outline},-1,0,0,0,100,100,1,0,1,4,3,8,{HOOK_MARGIN},{HOOK_MARGIN},{QUOTE_ASS_MARGINV},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    # Pre-compute start times for each chunk so we can clamp endings.
    chunk_starts = [max(0.0, line[0][1] - 0.05) for line in lines]

    events = []
    for i, line in enumerate(lines):
        start = chunk_starts[i]
        # STORY-ONLY CAPTIONS. Captions are how the owner reads along with the
        # narration — they were removed on 2026-08-07 because they collided
        # with the quote card ("I don't even know what to read first"). The
        # three-act format resolves that: during act 1 the quote is NOT on
        # screen, so captions have the frame to themselves. From the moment the
        # quote fades in, captions stop — the quote is the only thing to read
        # through the reading beat and the lesson.
        if quote_times:
            # Spoken quote: captions pause only while the quote line is up,
            # then resume for the lesson.
            if quote_times[0][0] - 0.35 <= start < quote_hide - 0.05:
                continue
        elif QUOTE_APPEAR > 0 and start >= QUOTE_APPEAR - 0.15:
            continue
        # The explained format: the explanation and the pitch are drawn by
        # edit_type.explain_events and the end card, so no word caption of the
        # same narration may run under them (a second, older layer).
        if explain and quote_times and start >= quote_times[0][0] - 0.35:
            continue
        # While the hook line is on screen it is the only text: no caption
        # chunk that would start under it (the hook's own words, captioned a
        # second time, bigger and gold-shadowed).
        if captions_from > 0 and start < captions_from - 0.05:
            continue
        # Minimum 600ms on screen; clamp to just before next chunk appears.
        natural_end = line[-1][2] + 0.15
        min_end     = start + 0.60
        next_start  = chunk_starts[i + 1] - 0.04 if i + 1 < len(lines) else float("inf")
        end = min(max(natural_end, min_end), next_start)

        text = " ".join(_ass_escape(w[0].strip().upper()) for w in line)

        # Scale pop 120%→100% over 120ms + gentle fade out — readable, not chaotic.
        anim = r"{\fscx120\fscy120\t(0,120,\fscx100\fscy100)\fad(60,180)}"
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},"
            f"Karaoke,,0,0,0,,{anim}{text}"
        )

    if TYPE_V2:
        # Callimachus's type: hook, quote, author, source, watermark and the
        # soft bands behind them, from src/edit_type.py. Captions (other
        # formats) keep the Karaoke style above.
        import edit_type
        header = header.replace(
            "\n\n[Events]", "\n" + "\n".join(edit_type.ass_styles()) + "\n\n[Events]", 1)
        events += _type_v2_events(hook, hook_starts or [], hook_hold, quote, author,
                                  quote_times or [], quote_hide, quote_from, video_end,
                                  band_plan, explain, third)
        out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
        return out_path
    if hook and hook_starts:
        # REEL_HOOK_CAPS applied only to the old drawtext hook; the karaoke
        # hook ignored it, so the edit's "big caps hook" rendered lower-case.
        ev = _hook_karaoke_events(hook.upper() if HOOK_CAPS else hook,
                                  hook_starts, hook_hold)
        if ev:
            events.insert(0, ev)
    if quote and quote_times:
        qev = _quote_karaoke_event(quote, author, quote_times, quote_hide)
        if qev:
            events.append(qev)

    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def _v2_band_plan(bg_clips: list, dur: float, n_bg: int) -> list:
    """[(start, end, band strength)] per shot, from how bright each picture
    is under the text (edit_type.band_strength): the full band on a bright
    sky, none on a night shot, so the type never darkens a frame that does
    not need it (preflight fails frames under 45/255)."""
    import edit_type
    plan, t = [], 0.0
    for clip, d in zip(bg_clips, _segment_durations(dur, n_bg)):
        skip = 0.0
        try:
            if CLIP_LEAD_SKIP > 0 and _audio_duration(Path(clip)) > CLIP_LEAD_SKIP + 3.0:
                skip = CLIP_LEAD_SKIP
        except Exception:  # noqa: BLE001
            pass
        plan.append((t, t + d, edit_type.band_strength(edit_type.picture_luma(clip, skip + d / 2))))
        t += d
    print("  type v2: band per shot " + " ".join(f"{k:.2f}" for _, _, k in plan))
    return plan


def _type_v2_events(hook: str, hook_starts: list, hook_hold: float, quote: str,
                    author: str, quote_times: list, quote_hide: float,
                    quote_from, video_end: float, band_plan: list = None,
                    explain: dict = None, third: dict = None) -> list:
    """REEL_TYPE=v2: every on-screen letter of an edit as ASS events.

    The hook shows from frame 0 (REEL_HOOK_FROM_START) fully drawn, its words
    turning gold as they are spoken, until `hook_hold`. The quote fills word
    by word from 0.3 s before its first word (or, when its words were not
    found in the narration, appears whole at `quote_from`) and stays, with
    the author and source, to the last frame. One soft band sits behind the
    text and reshapes from the hook to the quote, so the picture never
    flashes brighter at the hand-over. The watermark runs the whole video."""
    import edit_type
    events, hook_span, quote_span = [], None, None
    hook_block = quote_block = None
    if hook:
        hook_block = edit_type.layout_hook(hook, HOOK_EMPHASIS, caps=HOOK_CAPS)
        start = 0.0 if (HOOK_FROM_START or not hook_starts) else max(0.0, hook_starts[0] - 0.25)
        fade_in = 0 if start == 0.0 else 180
        events += edit_type.hook_events(hook_block, hook_starts, start, hook_hold, fade_in, 320, pop=True)
        hook_span = (start, hook_hold, fade_in)
    if third:
        # The third Short's formats (src/third_slot.py): the hook, then the
        # list items or the story with its verbatim quote, then the subscribe
        # outro and the follow line, exactly as on the edits.
        events += edit_type.bands(hook_block, hook_span, None, None, band_plan)
        events += edit_type.third_events(third["items"], band_plan)
        outro = third.get("outro")
        if outro:
            events += edit_type.outro_events(outro["words"], outro["times"], video_end,
                                             follow=edit_type.end_follow_wanted() and video_end >= 3.0)
        elif video_end >= 3.0 and edit_type.end_follow_wanted():
            events += edit_type.explain_follow_events(["x"], video_end)
        events += edit_type.watermark_events(edit_type.watermark_text(WATERMARK), 0.0, video_end)
        return events
    if quote and (quote_times or quote_from is not None):
        quote_block = edit_type.layout_quote(quote, author, QUOTE_EMPHASIS, QUOTE_SOURCE)
        q_start = max(0.0, quote_times[0][0] - 0.3) if quote_times else max(0.0, quote_from)
        q_end = max(quote_hide, video_end) if quote_hide > q_start else max(video_end, q_start + 6.0)
        if explain and quote_hide > q_start:
            # The explained format: the quote steps aside (a short fade) once
            # it has been read, and the explanation takes its place.
            q_end = quote_hide
        elif END_CARD and video_end > END_CARD_SECONDS + 1.0:
            q_end = min(q_end, max(q_start + 1.0, video_end - END_CARD_SECONDS))
        events += edit_type.quote_events(quote_block, quote_times, q_start, q_end, 220,
                                         fade_out_ms=300 if explain else 0)
        quote_span = (q_start, q_end)
    band_quote_span = quote_span
    card_start = None
    if explain and quote_block is not None and quote_span and explain.get("card_start") is None:
        # The shorter ending (no pitch, no card): the explanation runs until the
        # outro's first chunk (a beat before it), else to the last frame.
        o = explain.get("outro")
        clear = (edit_type.outro_start(o["times"]) - 0.05) if o else video_end
        events += edit_type.explain_events(explain["words"], explain["times"], explain["red"], clear)
        ex_end = min(clear, explain["times"][-1][1] + edit_type.EXPLAIN_TAIL_S)
        band_quote_span = (quote_span[0], max(quote_span[1], ex_end))
    elif explain and quote_block is not None and quote_span:
        # The journal card: from the pitch line's first word, and for at least
        # END_CARD_SECONDS even when the pitch is short. The explanation is
        # cleared off the frame a beat before.
        card_start = max(quote_span[1], min(explain["card_start"], video_end - END_CARD_SECONDS))
        events += edit_type.explain_events(explain["words"], explain["times"], explain["red"],
                                           card_start - 0.05)
        ex_end = min(card_start - 0.05, explain["times"][-1][1] + edit_type.EXPLAIN_TAIL_S)
        band_quote_span = (quote_span[0], max(quote_span[1], ex_end))
    bands = edit_type.bands(hook_block, hook_span, quote_block, band_quote_span, band_plan)
    # The follow line rides under the card's last line when both are on.
    outro = (explain or {}).get("outro")
    card_end = video_end
    if outro and card_start is not None:
        # The journal card stays whole through the pitch and fades as the
        # outro's first chunk arrives; the follow line moves under the outro.
        card_end = max(card_start + 0.5, min(video_end, edit_type.outro_start(outro["times"]) - 0.04))
    card_follow = (bool(END_CARD) and video_end >= 3.0 and edit_type.end_follow_wanted()
                   and card_end >= video_end)
    if card_start is not None and END_CARD and video_end > END_CARD_SECONDS + 1.0:
        events += edit_type.end_card_events(END_CARD.split("|"), END_CARD_ACCENT, card_start, card_end,
                                            follow=card_follow)
    elif END_CARD and video_end > END_CARD_SECONDS + 1.0:
        events += edit_type.end_card_events(END_CARD.split("|"), END_CARD_ACCENT,
                                            video_end - END_CARD_SECONDS, video_end,
                                            follow=card_follow)
    if (quote_block is not None and not END_CARD and video_end >= 3.0
            and edit_type.end_follow_wanted() and not explain):
        events += edit_type.follow_events(quote_block, video_end - edit_type.FOLLOW_SECONDS, video_end)
    if (explain and not END_CARD and not outro and explain.get("card_start") is None
            and video_end >= 3.0 and edit_type.end_follow_wanted()):
        events += edit_type.explain_follow_events(explain["words"], video_end)
    if outro:
        events += edit_type.outro_events(outro["words"], outro["times"], video_end,
                                         follow=edit_type.end_follow_wanted() and video_end >= 3.0)
    ends = [s[1] for s in (hook_span, quote_span) if s]
    events += edit_type.watermark_events(edit_type.watermark_text(WATERMARK), 0.0,
                                         video_end or (max(ends) if ends else 0.0))
    return bands + events


def _thumbnail_v2(hook: str, author: str, bg_path: Path, out_path: Path) -> Path:
    """REEL_TYPE=v2 thumbnail: the video's first frame, as a poster. The same
    hook (face, size, line breaks, gold emphasis) and band, the author in gold
    under a short rule, on the opening shot graded like the video."""
    import edit_type
    stem = Path(out_path).stem
    stem = stem[:-6] if stem.endswith(".thumb") else stem          # never t.thumb.thumb.ass
    ass = Path(out_path).with_name(stem + ".thumb.ass")
    ass.write_text(edit_type.thumbnail_document(hook, author, HOOK_EMPHASIS, HOOK_CAPS),
                   encoding="utf-8")
    # The opening shot of a painted edit is a clip of about 1.3 s: seeking to
    # 1.5 s left ffmpeg nothing to encode (exit 234 on the first live post,
    # 2026-11-12, so the Short went out without its poster). Seek inside it.
    try:
        seek = min(1.5, max(0.0, _audio_duration(Path(bg_path)) - 0.15))
    except Exception:  # noqa: BLE001  unreadable clip: let ffmpeg say so below
        seek = 0.5
    vf = [f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}"]
    if ENHANCE_ON:
        vf.append(ENH_SHARPEN)
    if MONO_AT_LOAD:
        vf.append("hue=s=0,eq=contrast=1.15")
    vf += ["eq=brightness=-0.05:contrast=1.06", "vignette=PI/4.6",
           f"ass='{_escape_filter_path(ass)}':fontsdir='{_escape_filter_path(edit_type.FONTS_DIR)}'"]
    cmd = ["ffmpeg", "-y", "-ss", f"{seek:.2f}", "-i", str(bg_path), "-vframes", "1",
           "-vf", ",".join(vf), "-q:v", "3", str(out_path)]
    try:
        proc.run(cmd, check=True, capture_output=True)
        return out_path
    except Exception as e:  # noqa: BLE001
        err = getattr(e, "stderr", b"") or b""
        err = err.decode("utf-8", "replace") if isinstance(err, (bytes, bytearray)) else str(err)
        print(f"  [thumbnail] v2 generation failed: {e}\n{err[-400:]}", file=__import__("sys").stderr)
        return None


def generate_thumbnail(hook: str, author: str, bg_path: Path, out_path: Path) -> Path:
    """Generate a 1080x1920 JPEG thumbnail.

    Layout:
      - Deep dark grade + dual vignette so the video reads as atmosphere
      - Large hook text (all-caps white) filling the centre — last line in gold
      - Thin gold separator line below the hook block
      - Author credit in small muted white at the bottom
      - Gold corner brackets as brand mark
    """
    if TYPE_V2:
        return _thumbnail_v2(hook, author, bg_path, out_path)
    HOOK_FS     = 130          # larger than before — fills the frame at grid size
    HOOK_LINE_H = HOOK_FS + 18
    hook_lines  = textwrap.wrap(hook.upper(), width=10) or [hook.upper()]
    n_lines     = len(hook_lines)
    block_h     = n_lines * HOOK_LINE_H

    text_centre_y  = int(H * 0.42)
    text_block_top = text_centre_y - block_h // 2
    text_block_bot = text_block_top + block_h

    vf_parts = [
        f"scale={W}:{H}:force_original_aspect_ratio=increase",
        f"crop={W}:{H}",
    ]
    if ENHANCE_ON:
        vf_parts += [ENH_SHARPEN, "curves=preset=increase_contrast"]
    vf_parts += [
        # Heavily darken so footage becomes pure atmosphere, not a recognisable scene.
        f"eq=brightness={BRIGHTNESS}:saturation=0.65:contrast=1.25",
        "vignette=PI/2.8:eval=init",
        # Second pass: dark gradient-like overlay — heavier at top/bottom, lighter
        # in the centre. Two semi-transparent boxes approximate a vertical gradient.
        f"drawbox=x=0:y=0:w={W}:h={H // 2}:color=black@0.30:t=fill",
        f"drawbox=x=0:y={H // 2}:w={W}:h={H // 2}:color=black@0.38:t=fill",
        # Middle band overlay for text legibility without fully blacking it out.
        f"drawbox=x=0:y={text_block_top - 40}:w={W}:h={block_h + 80}:color=black@0.45:t=fill",
    ]

    # Hook text — white with gold last line.
    for i, line in enumerate(hook_lines):
        is_punchline = (i == n_lines - 1)
        color    = "0xFFB830" if is_punchline else "white"   # warmer gold
        fontsize = HOOK_FS + 10 if is_punchline else HOOK_FS
        line_y   = text_block_top + i * HOOK_LINE_H
        vf_parts.append(
            f"drawtext=fontfile='{_escape_filter_path(Path(FONT))}':"
            f"text='{_escape(line)}':"
            f"fontcolor={color}:fontsize={fontsize}:"
            f"x=(w-text_w)/2:y={line_y}:"
            f"borderw=11:bordercolor=black@0.98:"
            f"shadowcolor=black@0.80:shadowx=5:shadowy=5"
        )

    # Thin gold separator below the hook block.
    sep_y = text_block_bot + 28
    vf_parts.append(
        f"drawbox=x={W//2 - 120}:y={sep_y}:w=240:h=4:color=0xFFB830@0.90:t=fill"
    )

    # Author credit.
    author_y = sep_y + 40
    vf_parts.append(
        f"drawtext=fontfile='{_escape_filter_path(Path(QUOTE_FONT))}':"
        f"text='{_escape(f'— {author.upper()}')}':"
        f"fontcolor=white@0.70:fontsize=46:"
        f"x=(w-text_w)/2:y={author_y}:"
        f"borderw=5:bordercolor=black@0.85"
    )

    # Gold corner brackets.
    vf_parts.extend(_frame_overlays())

    vf = ",".join(vf_parts)

    cmd = [
        "ffmpeg", "-y",
        "-ss", "1.5",
        "-i", str(bg_path),
        "-vframes", "1",
        "-vf", vf,
        "-q:v", "4",
        str(out_path),
    ]
    try:
        proc.run(cmd, check=True, capture_output=True)
        return out_path
    except Exception as e:
        print(f"  [thumbnail] generation failed: {e}", file=__import__("sys").stderr)
        return None


def _callout_overlays(word_timings: list, callout_words: list) -> list:
    """Return drawtext filters that flash each callout word large on screen."""
    if not word_timings or not callout_words:
        return []
    timing_map: dict[str, tuple] = {}
    for entry in word_timings:
        word, start, end = entry[0], float(entry[1]), float(entry[2])
        key = word.strip(".,!?;:\"'").lower()
        if key not in timing_map:
            timing_map[key] = (start, end)
    filters = []
    for cw in callout_words:
        key = cw.strip(".,!?;:\"'").lower()
        if key not in timing_map:
            continue
        start, end = timing_map[key]
        fade = 0.08
        alpha_expr = (
            f"if(lt(t,{start+fade:.3f}),(t-{start:.3f})/{fade},"
            f"if(gt(t,{end-fade:.3f}),({end:.3f}-t)/{fade},1))"
        )
        filters.append(
            f"drawtext=fontfile='{_escape_filter_path(Path(FONT))}':"
            f"text='{_escape(cw.upper())}':"
            f"fontcolor=white:fontsize=112:"
            f"x=(w-text_w)/2:y=(h/2)+80:"
            f"borderw=9:bordercolor=black@0.95:"
            f"shadowcolor=black@0.8:shadowx=5:shadowy=5:"
            f"alpha='{alpha_expr}':"
            f"enable='between(t,{start:.3f},{end:.3f})'"
        )
    return filters


def _frame_overlays() -> list:
    """Thin gold frame with corner brackets — a premium 'designed' border.

    Drawn last so it sits on top of everything. Static (no animation) because
    drawbox can't ramp alpha over time; the brackets read as intentional design
    at any thumbnail size.
    """
    if not FRAME_ON:
        return []
    # Inset past the phone-fullscreen crop (~120px/side) or the brackets are
    # invisible on iPhones — they sat at 34px and were entirely cropped away.
    I = max(SAFE_PX, 130)
    L = 110         # bracket arm length
    T = 6           # line thickness
    c = f"{FRAME_COLOR}@0.85"
    corners = [
        # (x, y) of each arm for the four corners
        (I, I, L, T), (I, I, T, L),                         # top-left
        (W - I - L, I, L, T), (W - I - T, I, T, L),         # top-right
        (I, H - I - T, L, T), (I, H - I - L, T, L),         # bottom-left
        (W - I - L, H - I - T, L, T), (W - I - T, H - I - L, T, L),  # bottom-right
    ]
    return [
        f"drawbox=x={x}:y={y}:w={w}:h={h}:color={c}:t=fill"
        for (x, y, w, h) in corners
    ]


EDGE_FILL_PX = 16


def edge_filled_enhance(src_label: str, out_label: str, painted: bool) -> str:
    """The enhance stage (bloom blend, grain), exactly as before, followed by
    `fillborders=right=16:mode=smear` on its output.

    Owner, 2026-11-16: "There a little red line that catches your eye on all
    the new shorts remove it". Diagnosed with scripts/edge_probe.py on GitHub's
    ffmpeg 8.0.1: `blend` (screen) overwrites the last 8 columns with a fixed
    dark colour and `noise=allf=t` with (213,45,20), the red strip. 1080 % 16
    = 8, so it is a vector-code tail bug on widths that are not a multiple of
    16 (this container's 6.1.1 does not show it). The 16 right-hand columns
    are refilled by smearing the picture beside them. Used for the painted AND
    the classic graph (both use blend and noise).

    Padding the frame to 1088 before the stage and cropping after was tried
    first and measured on the runner (edge-probe run 43804546836): it did NOT
    remove the strip (x1079 still corrupted), so do not go back to it."""
    import painter
    inner_out = "enhraw"
    inner = (painter.enhance_graph(src_label, inner_out) if painted
             else _enhance_graph(src_label, inner_out))
    return f"{inner};[{inner_out}]fillborders=right={EDGE_FILL_PX}:mode=smear[{out_label}]"


def _enhance_graph(src_label: str, out_label: str) -> str:
    """Return a filtergraph segment that takes [src_label] and emits [out_label]
    after the full cinematic enhancement chain (denoise → sharpen → grade is
    applied by the caller before this; here we add bloom → grain).

    Bloom needs to split the stream, blur one copy and screen it back, which is
    why enhancement lives in filter_complex rather than a simple -vf chain.
    """
    grain = f",noise=alls={ENH_GRAIN}:allf=t" if ENH_GRAIN > 0 else ""
    # Cinematic mode warms the glow into HALATION (highlights bleed amber, like
    # light blooming on film emulsion) and deepens the vignette for a darker,
    # more theatrical frame.
    # vignette angle is INVERSE strength: PI/5.2 is a heavy, theatrical
    # darkening of the edges, PI/4.5 is milder. Stacked on top of generated
    # stills — which already arrive dark and pre-graded — it was a third layer
    # of darkening after the grade and the eq, and the owner's verdict on the
    # published shorts was blunt: "the background is way too dark because of
    # the filters". Generated sources get the mild vignette.
    gen = _generated_backgrounds_active()
    if CINEMATIC_ON:
        glow_tint = ",colorbalance=rh=0.20:gh=0.06:bh=-0.16"
        vig = "vignette=PI/4.2" if gen else "vignette=PI/5.2"
    else:
        glow_tint = ""
        vig = "vignette=PI/3.8" if gen else "vignette=PI/4.5"
    return (
        f"[{src_label}]split[base][glowsrc];"
        f"[glowsrc]gblur=sigma={GLOW_SIGMA},eq=brightness={GLOW_BRIGHT}{glow_tint}[glow];"
        f"[base][glow]blend=c1_expr=A:c2_expr=A:c0_mode=screen:c0_opacity={GLOW_OPACITY}"
        f"{grain},{vig}[{out_label}]"
    )


def render_reel(quote: str, author: str, audio_path: Path, out_path: Path,
                theme: str = "", word_timings: list = None,
                hook: str = "", callout_words: list = None,
                music_path: Path = None, mission: str = "") -> Path:
    # Mix an attention "whoosh" under the opening before anything else so the
    # rest of the pipeline just sees a normal audio track. Never let it break a
    # run: on any failure fall back to the raw voiceover.
    audio_for_render = audio_path
    if HOOK_SOUND_ON:
        try:
            hook_wav = Path(out_path).with_suffix(".hook.wav")
            mixed = Path(out_path).with_suffix(".mix.m4a")
            _make_hook_sound(hook_wav)
            _mix_intro_sound(audio_path, hook_wav, mixed)
            audio_for_render = mixed
        except Exception as e:  # noqa: BLE001
            print(f"  hook sound unavailable ({e}); using plain voiceover")

    # Mix a subtle bass-thud at every word onset so captions have audio impact.
    if word_timings and WORD_CLICKS_ON:
        try:
            _pre_dur = _audio_duration(audio_for_render) + 1.0
            click_wav = Path(out_path).with_suffix(".clicks.wav")
            _make_word_click_track(word_timings, _pre_dur, click_wav)
            mixed_click = Path(out_path).with_suffix(".mixclick.m4a")
            _mix_word_clicks(audio_for_render, click_wav, mixed_click)
            audio_for_render = mixed_click
        except Exception as e:  # noqa: BLE001
            print(f"  word click track failed ({e}); skipping")

    # Tail after the last word. Edits hold longer so the music lands the end.
    dur = _audio_duration(audio_for_render) + float(os.environ.get("REEL_TAIL", "1.0"))

    # Fetch multiple background clips for dynamic B-roll variety.
    # Default: 3 clips (one cut every ~10s). Override via REEL_BG_CLIPS.
    n_bg = max(1, int(os.environ.get("REEL_BG_CLIPS", "3")))
    bg_clips = []
    base_offset = int(os.environ.get("REEL_BG_OFFSET", "0"))
    for _i in range(n_bg):
        # Space picks 7 apart so consecutive clips look visually distinct.
        os.environ["REEL_BG_OFFSET"] = str(base_offset + _i * 7)
        _clip_path = (
            Path(out_path).with_suffix(".bg.mp4") if _i == 0
            else Path(out_path).with_suffix(f".bg{_i}.mp4")
        )
        bg_clips.append(fetch_background(theme, _clip_path, clip_idx=_i))
    os.environ["REEL_BG_OFFSET"] = str(base_offset)  # restore

    # width=22 keeps the serif quote inside the phone-fullscreen safe band.
    quote_lines = textwrap.wrap(quote, width=22) or [quote]

    day = _air_day().toordinal()

    # When captions occupy the lower-middle, lift the quote card up so they don't
    # collide; otherwise keep the original date-varied placement.
    # STYLE "caption_only" (modern viral clip style): NO quote/author card at
    # all — the b-roll + big centered karaoke captions ARE the video.
    show_quote = STYLE != "caption_only" and not (CAPTIONS_ONLY and word_timings)
    caption_band = bool(word_timings) and CAPTIONS_ON

    # vary text vertical position: 0 -> centered, 1 -> upper third
    upper_third = (day % 2) == 1
    # When captions occupy the lower-middle, park the quote/author in the upper
    # third to clear the caption band; otherwise keep the date-varied placement.
    if caption_band or upper_third:
        center_expr = "h/3"
    else:
        center_expr = "(h/2)-80"

    # Render the quote as one drawtext per wrapped line with explicit, deterministic
    # Y offsets. Passing the wrapped quote to a single drawtext with embedded "\n"
    # is unreliable across ffmpeg builds (the newlines collapse and the lines draw
    # on top of each other), so we lay each line out ourselves around center_expr.
    QUOTE_FONTSIZE = 68
    LINE_H = QUOTE_FONTSIZE + 22  # font height + line spacing
    n_lines = len(quote_lines)
    half_block = (n_lines * LINE_H) // 2
    author_y = f"{center_expr}+{half_block + 40}"

    # vary color grading by date
    br, sat, con = _GRADES[day % len(_GRADES)]

    # slow Ken Burns push-in over the clip's frames.
    # NOTE: zoompan with d>1 on a *video* input holds each input frame for d
    # frames, which freezes the background on its first frame for the whole
    # Short. Use d=1 (one output frame per input frame, so the clip keeps
    # playing) and drive the zoom off `on` (the running output-frame index)
    # rather than self-referencing `zoom`, which does not accumulate when d=1.
    total_frames = max(1, int(dur * 30))
    # Gentle, slow Ken Burns for a meditative feel — a barely-there drift rather
    # than an obvious push-in (reach ~1.08x by the end instead of ~1.15x).
    zoom_inc = 0.08 / total_frames
    zoompan = (
        f"zoompan=z='min(1.0+{zoom_inc:.6f}*on,1.08)':d=1:"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30"
    )

    # Pre-overlay chain: geometry + motion + cinematic enhancement + grade,
    # applied to the raw clip BEFORE any text is drawn (so denoise/sharpen/bloom
    # work on footage, not on the gold type). Bloom itself is added later via
    # _enhance_graph because it needs to split the stream.
    pre_parts = [
        f"scale={W}:{H}:force_original_aspect_ratio=increase",
        f"crop={W}:{H}",
        zoompan,
    ]
    if ENHANCE_ON:
        # increase_contrast deepens shadows — a fifth darkening pass on
        # generated stills. Denoise and sharpen still apply; only the contrast
        # bump is skipped, since the cinematic S-curve below already shapes
        # tone and does it with a generated-aware curve.
        pre_parts += [ENH_DENOISE, ENH_SHARPEN]
        if not _generated_backgrounds_active():
            pre_parts.append("curves=preset=increase_contrast")
    # GENERATED backgrounds arrive already dark and already graded, unlike the
    # bright flat stock footage this grade was tuned for. Stacking the full
    # darkening on top produced exactly what the visual QA flagged on
    # 2026-08-07: "background statue is too dark and murky". Lift the brightness
    # and ease off the contrast when the source is generated — the look still
    # comes from this grade, it just stops double-applying.
    _br, _con = br, con
    if _generated_backgrounds_active():
        # Clamped to the preset's OWN darkening, so the lift can cancel the
        # grade but never push past neutral into a washed-out frame. _GRADES
        # ranges from -0.15 to -0.25, so a flat 0.22 would have over-brightened
        # the lightest preset by +0.07.
        _br = br + min(GEN_BRIGHT_LIFT, -br)
        _con = 1.0 + (con - 1.0) * 0.5
    # BRIGHTNESS_LIFT is what the preflight "too dark" retry raises. Until
    # 2026-10-19 the retry raised REEL_BRIGHTNESS, which only the THUMBNAIL
    # reads: the video grade takes its brightness from the date-rotated
    # _GRADES preset, so all five attempts rendered the identical too-dark
    # frame (28.1/255 every time) and the whole day posted nothing.
    pre_parts.append(
        f"eq=brightness={_br - EXTRA_DARKEN + BRIGHTNESS_LIFT:.3f}:saturation={sat}:contrast={_con}"
    )
    # ---- CINEMATIC grade (Nolan/Hoytema register): teal-cooled shadows, warm
    # amber highlights (the Hollywood teal-orange), a filmic S-curve that crushes
    # blacks and rolls off highlights, and a whisper of desaturation so the
    # colour that remains reads as deliberate. Toggle REEL_CINEMATIC=0.
    if CINEMATIC_ON:
        # The S-curve's shadow point (0.22 -> 0.13) CRUSHES blacks, and
        # gamma=0.97 darkens on top. That is correct for bright flat stock and
        # wrong for generated stills, which arrive dark and already graded —
        # the fourth darkening stage in a row, and why the owner said "still
        # too dark" after the first two were eased. For generated sources the
        # shadow point LIFTS instead (0.22 -> 0.26) and gamma opens up.
        if _generated_backgrounds_active():
            curve = ("curves=r='0/0.02 0.22/0.26 0.5/0.54 0.78/0.86 1/1':"
                     "g='0/0.02 0.5/0.53 1/1':b='0/0.04 0.5/0.52 1/0.98'")
            tone = "eq=saturation=0.94:contrast=1.02:gamma=1.10"
        else:
            curve = ("curves=r='0/0 0.22/0.13 0.5/0.5 0.78/0.85 1/1':"
                     "g='0/0 0.5/0.49 1/1':b='0/0.02 0.5/0.48 1/0.97'")
            tone = "eq=saturation=0.92:contrast=1.06:gamma=0.97"
        pre_parts += [
            "colorbalance=rs=-0.08:gs=-0.02:bs=0.10:rm=0.03:bm=-0.03:"
            "rh=0.09:gh=0.03:bh=-0.08",
            curve,
            tone,
        ]
    # Experimental colour-world variants (set by src/experiments.py per post,
    # logged to posts.csv, compared in channel_report). Env: REEL_GRADE_VARIANT.
    _grade_variant = os.environ.get("REEL_GRADE_VARIANT", "").strip()
    if _grade_variant == "warm_gold":
        # candlelit bronze: warm highs, amber mids — leans into the gold text
        pre_parts.append("colorbalance=rm=0.06:gm=0.02:bm=-0.06:rh=0.04:bh=-0.04")
    elif _grade_variant == "obsidian":
        # cold marble: steel-blue shadows, desaturated — statue/museum register
        pre_parts.append("colorbalance=rs=-0.05:bs=0.07:bm=0.03,eq=saturation=0.82")

    # MONOCHROME for stoic edits: black and white with a contrast lift, the
    # look of the genre. It MUST be the last colour step. It used to sit
    # before the grade experiment above, which tints every post (round-robin
    # warm_gold / obsidian): warm_gold on a black-and-white frame is olive
    # green, and 4 of the first 8 live edits (2026-10-02..08, every other
    # post) aired green. (Text is drawn later, so the gold credit keeps its
    # colour; the bloom takes its chroma from this graded base.)
    if os.environ.get("REEL_MONO", "0") not in ("0", "", "false", "False"):
        pre_parts.append("hue=s=0,eq=contrast=1.15")

    # PAINTED picture (REEL_PICTURE=painted, src/painter.py): its own colour
    # grade replaces everything after the geometry (the date-rotated grade,
    # the cinematic teal-orange, the grade experiment); a single clip moves
    # sub-pixel like the rest. Black-and-white stays the last colour step if
    # it is asked for explicitly.
    import painter
    painted = painter.enabled()
    if painted:
        _mono = os.environ.get("REEL_MONO", "0") not in ("0", "", "false", "False")
        pre_parts = (pre_parts[:2] + [painter.motion_filter(0, total_frames)]
                     + painter.grade_parts(BRIGHTNESS_LIFT, EXTRA_DARKEN)
                     + (["hue=s=0,eq=contrast=1.15"] if _mono else []))

    # Overlay filters (quote, hook, captions, frame) drawn on top, after the
    # enhancement chain has finished grading the footage.
    vf_parts: list = []

    # SPOKEN QUOTE: when the voice reads the quote, find its words in the
    # narration. If they match, the static card is replaced by a word-by-word
    # line that is on screen only while the quote is being said, then hands
    # over to the lesson's captions at the next spoken word. No match (older
    # audio, a TTS that mangled a word) falls back to the static card.
    quote_times, quote_hide = [], 0.0
    explain_plan = None
    third_plan = _third_plan(word_timings, hook, dur) if (TYPE_V2 and THIRD_PLAN and hook) else None
    if QUOTE_SPOKEN and QUOTE_APPEAR > 0 and quote and not third_plan:
        quote_times = _phrase_times(quote, word_timings, QUOTE_APPEAR)
        if quote_times:
            q_end = quote_times[-1][1]
            nxt = [float(w[1]) for w in word_timings if float(w[1]) > q_end + 0.02]
            quote_hide = max(q_end + 0.35, nxt[0]) if nxt else q_end + 1.0
            if TYPE_V2:
                # No empty ending: the quote, author and source stay to the
                # last frame (the classic line left ~2 s of bare picture).
                quote_hide = dur
                explain_plan = _explain_plan(word_timings, q_end)
                if explain_plan:
                    quote_hide = max(q_end + 0.3, explain_plan["times"][0][0] - 0.1)
            print(f"  spoken quote: {quote_times[0][0]:.1f}s -> {quote_hide:.1f}s")
        else:
            print("  spoken quote: words not found in narration — static card")

    if show_quote and not quote_times and not TYPE_V2:
        # Fade the quote in as the hook fades out so only one primary text is
        # on screen at a time. If no hook is shown, appear from the start.
        # THREE-ACT TIMING. QUOTE_APPEAR is set by daily_post to the moment the
        # story narration STOPS, so the quote lands in silence and the viewer
        # can read it before the lesson speaks. Owner, 2026-08-07: "I have a
        # hard time reading the quote while also listening to the dialogue."
        # Falls back to the old hook-handoff timing when unset (backups, manual
        # renders, any caller that has no two-part audio).
        if QUOTE_APPEAR > 0:
            quote_fade_dur = 0.6
            quote_alpha = f"min(1,max(0,(t-{QUOTE_APPEAR:.2f})/{quote_fade_dur:.2f}))"
        elif hook and HOOK_TEXT_ON:
            hook_fade = 0.4
            quote_appear = HOOK_HOLD          # start fading in when hook starts fading
            quote_fade_dur = hook_fade + 0.2  # slightly longer for a softer entrance
            quote_alpha = f"min(1,max(0,(t-{quote_appear})/{quote_fade_dur:.2f}))"
        else:
            quote_alpha = "1"

        # Quote lines — serif font, warm parchment color.
        for i, line in enumerate(quote_lines):
            offset = i * LINE_H - half_block
            line_y = f"{center_expr}{offset:+d}"
            vf_parts.append(
                f"drawtext=fontfile='{_escape_filter_path(Path(QUOTE_FONT))}':"
                f"text='{_escape(line)}':"
                f"fontcolor={QUOTE_COLOR}:fontsize={QUOTE_FONTSIZE}:"
                f"x=(w-text_w)/2:y={line_y}:"
                # A thin dark outline, not a backing plate. Generated
                # backgrounds put bright things (a candle flame) behind the
                # centre of frame, and a drop shadow alone lost the lower lines
                # against it — QA flagged exactly that. An outline hugs the
                # glyphs so it reads as type, where a box would reintroduce the
                # black-slab look the owner just asked to remove.
                f"box=0:borderw=3:bordercolor=black@0.55:"
                f"shadowcolor=black@0.9:shadowx=4:shadowy=4:"
                f"alpha='{quote_alpha}'"
            )

        # Thin gold divider line between quote block and author.
        divider_y = f"{center_expr}+{half_block + 18}"
        vf_parts.append(
            f"drawbox=x=(w-240)/2:y={divider_y}:w=240:h=2:"
            f"color={DIVIDER_COLOR}@0.85:t=fill"
        )

        # Author — antique bronze, all-caps, slightly smaller than quote.
        author_upper = _escape(f"— {author.upper()}")
        vf_parts.append(
            f"drawtext=fontfile='{_escape_filter_path(Path(QUOTE_FONT))}':"
            f"text='{author_upper}':"
            f"fontcolor={AUTHOR_COLOR}:fontsize=38:"
            f"x=(w-text_w)/2:y={author_y}:"
            f"shadowcolor=black@0.8:shadowx=3:shadowy=3:"
            f"alpha='{quote_alpha}'"
        )

    # Hook timing is computed once, independent of the drawtext card: for the
    # story format the ASS karaoke IS the hook and the card is off entirely.
    hook_starts = _hook_word_times(hook, word_timings) if (hook and HOOK_FOLLOW) else []
    # HOLD UNTIL IT HAS BEEN SAID. The fixed 2.2s was set when hooks were four
    # words; a 20-word story hook cannot be read in that time and the card was
    # gone before the eye finished.
    hook_hold = max(HOOK_HOLD, hook_starts[-1] + 0.9) if hook_starts else HOOK_HOLD
    # ONE TEXT AT A TIME. Owner, 2026-09-24: "the hook tts displayed double,
    # one with white black-outlined text and one with white gold larger text —
    # it should be just one." The hook line holds until the NEXT spoken word
    # begins, and the captions start from that word (see _build_ass
    # captions_from), so the two layers hand over instead of overlapping.
    # Decided by TIME, not by counting words: the old word-count skip broke
    # whenever the voice engine tokenised the hook differently from the script.
    caption_from = 0.0
    if hook_starts:
        nxt = [w[1] for w in word_timings if w[1] > hook_starts[-1] + 0.05]
        if nxt:
            hook_hold = max(hook_starts[-1] + 0.4, min(hook_hold, nxt[0]))
        if quote_times:
            # The spoken quote fades in 0.3s before its first word; the hook
            # must be gone by then or both lines share the screen (edit preview 3).
            hook_hold = max(hook_starts[-1] + 0.4,
                            min(hook_hold, quote_times[0][0] - 0.3))
        caption_from = hook_hold

    # Hook card: big, bold, scroll-stopping text flashed over the opening, then
    # faded out so the clean quote is what remains. Drawn after the quote so it
    # sits on top during those first seconds.
    # The karaoke follower IS the hook when narration timings are available;
    # drawing the static card as well would stack two copies of the same words.
    if hook and HOOK_TEXT_ON and not hook_starts and not TYPE_V2:
        # Wrap short and auto-fit the fontsize so the longest line stays inside
        # the phone-fullscreen safe band. DejaVu Sans Bold averages ~0.62em per
        # char; without this a 15-char hook at 94px was cropped on iPhones.
        hook_text = hook.upper() if HOOK_CAPS else hook
        hook_lines = textwrap.wrap(hook_text, width=HOOK_WRAP) or [hook_text]
        max_chars = max(len(l) for l in hook_lines)
        safe_w = W - 2 * SAFE_PX
        hook_fs = min(HOOK_FONTSIZE, int(safe_w / (0.62 * max_chars)))
        HOOK_LINE_H = hook_fs + 18
        h_half = (len(hook_lines) * HOOK_LINE_H) // 2
        fade = 0.4  # seconds to fade the card out after HOOK_HOLD

        starts = hook_starts        # always empty here by the guard above
        # HOLD UNTIL IT HAS BEEN SAID. A fixed 2.2s was set when hooks were four
        # words; a 20-word story hook cannot be read in that time and the card
        # was gone before the eye finished. With narration timings available the
        # hook stays until its last word is spoken.
        hold = hook_hold
        vis = f"alpha='if(lt(t,{hold}),1,max(0,1-(t-{hold})/{fade}))'"
        gate = f"enable='lt(t,{hold + fade})'"
        # The word-by-word follower is drawn by the ASS layer (see
        # _hook_karaoke_events), which lets libass do proportional layout,
        # centring and wrapping. A first attempt positioned each word with
        # drawtext at 0.62*fontsize*len(word) and the spacing visibly drifted —
        # that ratio is a monospace assumption and the font is proportional.
        for i, line in enumerate(hook_lines):
                offset = i * HOOK_LINE_H - h_half
                line_y = f"(h/2)-150{offset:+d}"
                vf_parts.append(
                    f"drawtext=fontfile='{FONT}':text='{_escape(line)}':"
                    f"fontcolor={HOOK_COLOR}:fontsize={hook_fs}:"
                    f"x=(w-text_w)/2:y={line_y}:"
                    f"borderw=7:bordercolor=black@0.9:"
                    f"shadowcolor=black@0.7:shadowx=3:shadowy=3:"
                    f"{vis}:{gate}"
                )

    # Mission counter — small bronze line at the top of frame ("DAY 47 · UNTIL
    # DISCIPLINE IS COOL AGAIN"). Enrols viewers in the streak; auto-fits the
    # phone-fullscreen safe band like the hook does.
    # OFF by default since 2026-08-07. It sat at y=265, which is exactly where
    # YouTube's own auto-caption box lands, so on a real phone the two
    # overlapped into an unreadable smear (see the owner's screenshots). It is
    # also a line nobody reads mid-scroll: a 32px bronze strapline cannot
    # compete with a hook card. Re-enable with REEL_MISSION=1.
    if mission and MISSION_ON:
        m_safe_w = W - 2 * SAFE_PX
        m_fs = min(32, int(m_safe_w / (0.55 * max(len(mission), 1))))
        vf_parts.append(
            f"drawtext=fontfile='{_escape_filter_path(Path(QUOTE_FONT))}':"
            f"text='{_escape(mission.upper())}':"
            f"fontcolor={AUTHOR_COLOR}@0.9:fontsize={m_fs}:"
            # y=265 clears the corner-bracket arms (inset 130 + arm length 110)
            f"x=(w-text_w)/2:y=265:"
            f"shadowcolor=black@0.8:shadowx=2:shadowy=2"
        )

    # flash callout words (concrete nouns) centered on screen when spoken —
    # off by default (distracting); enable with REEL_CALLOUTS=1.
    if CALLOUTS_ON:
        co_timings = word_timings or []
        if explain_plan and quote_times:
            # The explained format owns the frame from the quote on.
            co_timings = [w for w in co_timings if float(w[2]) <= quote_times[0][0] - 0.35]
        vf_parts.extend(_callout_overlays(co_timings, callout_words or []))

    # burn in karaoke captions last so they sit on top
    ass_path = None
    # v2 draws every letter in the ASS pass, including a hook with no
    # narration match and the quote card when its words were not found.
    v2_hook = TYPE_V2 and bool(hook) and HOOK_TEXT_ON
    v2_static_quote = TYPE_V2 and show_quote and bool(quote) and not quote_times and not third_plan
    if caption_band or quote_times or v2_hook or v2_static_quote:
        # The hook is SPOKEN first, and its words are already on screen as the
        # big hook card — captioning them too made the intro read as doubled
        # text with off-looking timing (and in caption_only style the centred
        # captions sat directly ON TOP of the hook card). Skip the hook's words
        # in the caption track; captions begin with the voiceover body.
        cap_timings = word_timings
        # The hook's words are carried by the karaoke line (or the drawtext
        # card); captioning them a second time reads as doubled text.
        if hook and (hook_starts or HOOK_TEXT_ON) and word_timings:
            n_hook = len(hook.split())
            if len(word_timings) > n_hook + 2:
                cap_timings = word_timings[n_hook:]
        ass_path = Path(out_path).with_suffix(".captions.ass")
        v2_args = {}
        if TYPE_V2:
            # The static quote appears where the classic card faded in, and
            # never under the hook.
            hook_end = hook_hold if v2_hook else 0.0
            v2_args = {"video_end": dur, "explain": explain_plan, "third": third_plan,
                       "quote_from": (max(QUOTE_APPEAR, hook_end) if v2_static_quote else None),
                       "band_plan": _v2_band_plan(bg_clips, dur, n_bg)}
        # Pass the hook through so libass draws the word-by-word follower in
        # the same subtitle pass — proportional layout and centring for free.
        _build_ass(cap_timings if caption_band else [], ass_path,
                   hook=hook if (hook_starts or v2_hook) else "",
                   hook_starts=hook_starts, hook_hold=hook_hold,
                   captions_from=caption_from,
                   quote=quote if (quote_times or v2_static_quote) else "", author=author,
                   quote_times=quote_times, quote_hide=quote_hide, **v2_args)
        if TYPE_V2:
            # The fonts travel with the repo (assets/fonts/ttf): the runner
            # only has DejaVu and Liberation.
            import edit_type
            vf_parts.append(f"ass='{_escape_filter_path(ass_path)}'"
                            f":fontsdir='{_escape_filter_path(edit_type.FONTS_DIR)}'")
        else:
            vf_parts.append(f"ass='{_escape_filter_path(ass_path)}'")

    # Thin gold frame + corner brackets, drawn on top of everything.
    vf_parts.extend(_frame_overlays())

    # Build the video filtergraph.
    # Multi-clip B-roll: scale/crop each clip, concat, then apply
    # zoompan/grade/overlays on the concatenated stream.
    # Single-clip: original chain unchanged.
    overlay_chain = ",".join(vf_parts)
    if n_bg > 1:
        seg_dur = dur / n_bg
        seg_durs = _segment_durations(dur, n_bg)
        # Normalise every clip to identical SAR, fps and pixel format BEFORE
        # concat. Stock clips arrive with mixed sample-aspect-ratios and frame
        # rates; the concat filter rejects mismatched segments ("Error
        # reinitializing filters"), so this normalisation is required.
        geo = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},setsar=1,fps=30,format=yuv420p"
        )
        # Motion is applied PER SEGMENT, before concat, so each clip gets a
        # full camera move instead of sharing one zoom stretched across the
        # whole video. Trim first, then move, so the move is timed to the
        # segment's own length.
        seg_frames = max(1, int(seg_dur * 30))
        if painted:
            # PAINTED (src/painter.py): bars baked into a stock fallback clip
            # are cropped before the frame is filled, and every shot moves by
            # a sub-pixel perspective move instead of zoompan's whole pixels.
            bar_crops = painter.source_crops(bg_clips)
            bg_segs = [
                f"[{_i}:v]{bar_crops[_i]}{geo},"
                # an ANIMATED painting (src/animator.py) keeps its own motion and
                # holds its last frame when the shot is longer than the clip
                + (f"tpad=stop_mode=clone:stop_duration={seg_durs[_i]:.3f},"
                   if _i in painter.ANIMATED else "")
                + f"trim=0:end={seg_durs[_i]:.3f},setpts=PTS-STARTPTS"
                + ("" if _i in painter.ANIMATED else
                   f",{painter.motion_filter(_i, max(2, int(round(seg_durs[_i] * 30))))}")
                + (f",{painter.HOOK_CONTRAST}" if _i == 0 and painter.emotion() else "")
                + f"[bgseg{_i}]"
                for _i in range(n_bg)
            ]
        else:
            bg_segs = [
                f"[{_i}:v]{geo},trim=0:end={seg_durs[_i]:.3f},setpts=PTS-STARTPTS"
                + (f",{_motion(_i, max(1, int(seg_durs[_i] * 30)))}"
                   if MOTION_ON and not _generated_backgrounds_active() else "")
                + f"[bgseg{_i}]"
                for _i in range(n_bg)
            ]
        refs = "".join(f"[bgseg{_i}]" for _i in range(n_bg))
        bg_segs.append(f"{refs}concat=n={n_bg}:v=1[rawbg]")
        # pre_parts[:3] = scale+crop+zoompan. The first two ran per-clip above
        # and the zoompan is now per-segment too, so only the grade is left.
        post_geo = ",".join(pre_parts[3:])
        segs = [
            *bg_segs,
            f"[rawbg]{post_geo}[graded]",
        ]
    else:
        segs = [f"[0:v]{','.join(pre_parts)}[graded]"]

    if ENHANCE_ON:
        segs.append(edge_filled_enhance("graded", "enh", painted))
        last = "enh"
    else:
        last = "graded"
    # Atmosphere goes on AFTER the grade and BEFORE the text, so the haze sits
    # in the scene rather than fogging the type.
    if ATMOS_ON:
        segs.append(_atmosphere_graph(last, "atmos", dur))
        last = "atmos"
    segs.append(
        f"[{last}]{overlay_chain}[vout]" if overlay_chain else f"[{last}]copy[vout]"
    )
    vgraph = ";".join(segs)

    # Input list: all bg clips (stream-looped so every clip fills its segment),
    # then audio, then optional music. Audio index = number of bg clips.
    clip_inputs: list = []
    for _ci, _clip in enumerate(bg_clips):
        if painted and _ci in painter.ANIMATED:
            clip_inputs += ["-i", str(_clip)]          # plays once; the graph holds its last frame
            continue
        # Stock clips often open on a fade from black: edit preview 4 showed
        # 0.6s of near-black (luma 20/255) where a segment started on one.
        # Skip the opening of any clip long enough to spare it.
        skip = []
        try:
            if CLIP_LEAD_SKIP > 0 and _audio_duration(Path(_clip)) > CLIP_LEAD_SKIP + 3.0:
                skip = ["-ss", f"{CLIP_LEAD_SKIP:.2f}"]
        except Exception:  # noqa: BLE001
            pass
        clip_inputs += ["-stream_loop", "-1", *skip, "-i", str(_clip)]
    audio_in = len(bg_clips)
    inputs = [*clip_inputs, "-i", str(audio_for_render)]

    sfx_track = None
    if SFX_ON:
        try:
            import sfx as sfx_mod
            seed = os.environ.get("REEL_SFX_SEED") or _air_day().isoformat()
            cue_list = sfx_mod.cues(QUOTE_APPEAR, seed)
            sfx_track = _make_sfx_track(cue_list, dur, Path(out_path).with_suffix(".sfx.wav"))
            if sfx_track:
                print("  sfx: " + ", ".join(f"{Path(p).stem} at {t:.2f}s" for p, t in cue_list))
        except Exception as e:  # noqa: BLE001
            print(f"  sfx unavailable ({e}); rendering without")
            sfx_track = None

    if music_path and Path(music_path).exists():
        # Mix background music at low volume under the voiceover.
        vol = _music_volume()
        music_in = audio_in + 1
        # Sound effects join AFTER the voice+music mix, so the music does not
        # duck under them (the ducking is keyed on the voice alone).
        voice_music = "[voice][music]amix=inputs=2:duration=first:dropout_transition=2"
        if sfx_track:
            sfx_in = music_in + 1
            voice_music += (f"[vm];[{sfx_in}:a]volume={SFX_VOLUME}[sfx];"
                            f"[vm][sfx]amix=inputs=2:duration=first:normalize=0")
        filter_complex = (
            f"{vgraph};"
            # apad: amix ends with its FIRST input, so without padding the
            # music cut out with the last word and every Short's tail was a
            # second of dead silence. -t caps the padded stream.
            f"[{audio_in}:a]volume=1.0,apad,asplit=2[voice][vkey];"
            # DUCKING. Owner, 2026-10-05: "the music is a bit too loud compared
            # to the voice ... make the voice a bit louder than the music".
            # The music stays full in the lead-in and the tail, and drops
            # under the voice whenever a word is spoken (sidechain keyed on
            # the voice), so the bed can stay big without burying the words.
            f"[{music_in}:a]volume={vol}[mraw];"
            f"[mraw][vkey]sidechaincompress=threshold={DUCK_THRESHOLD}:ratio={DUCK_RATIO}"
            f":attack=15:release=350:makeup=1[music];"
            # amix averages its inputs (voice lands at ~half level), so restore
            # loudness and hard-cap, then normalise the whole track to YouTube's
            # -14 LUFS reference so every Short lands consistently LOUD (viewer
            # feedback: intros felt quiet). aresample restores 44.1k — loudnorm
            # internally upsamples to 192 kHz.
            f"{voice_music},"
            f"volume=1.9,alimiter=limit=0.95,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[aout]"
        )
        inputs += ["-stream_loop", "-1", "-i", str(music_path)]
        if sfx_track:
            inputs += ["-i", str(sfx_track)]
        audio_map = ["-map", "[aout]"]
    else:
        # No music: still normalise to -14 LUFS so loudness never depends on
        # whether the music bed happened to be available. apad: with no music
        # the audio stream used to stop at the last word while the picture ran
        # on (13.0s of audio in a 15.1s voice-only video); -t caps it.
        head = f"[{audio_in}:a]"
        if sfx_track:
            sfx_in = audio_in + 1
            inputs += ["-i", str(sfx_track)]
            head = (f"[{sfx_in}:a]volume={SFX_VOLUME}[sfx];"
                    f"[{audio_in}:a][sfx]amix=inputs=2:duration=first:normalize=0,")
        filter_complex = (
            f"{vgraph};"
            f"{head}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,apad[aout]"
        )
        audio_map = ["-map", "[aout]"]

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-t", f"{dur:.2f}",
        "-filter_complex", filter_complex,
        "-map", "[vout]", *audio_map,
        "-c:v", "libx264", "-preset", X264_PRESET, "-crf", X264_CRF,
        "-c:a", "aac", "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        str(out_path),
    ]
    # The one call in this pipeline that is SUPPOSED to take minutes. It gets
    # its own deadline rather than the short default, which is what killed
    # every run from 2026-09-18 onward.
    proc.run(cmd, check=True, capture_output=True,
             timeout=proc.RENDER_TIMEOUT)
    if painted:
        # No frame may show letterbox or pillarbox bars. A slot that does is
        # banned for the retry (filled from stock), and "black frame" makes
        # daily_post's retry move the stock picks too.
        bounds = [0.0]
        for _d in (seg_durs if n_bg > 1 else [dur]):
            bounds.append(bounds[-1] + _d)
        bad = painter.frame_fill_failures(Path(out_path), bounds)
        if bad:
            raise RuntimeError(f"frame fill: black frame bars in slots "
                               f"{sorted({b['slot'] for b in bad})}: {bad[:3]}")
    return out_path
