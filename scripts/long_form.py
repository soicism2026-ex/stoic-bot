"""Long videos: a 5-minute 16:9 video on ONE Stoic theme, every other week.

Owner, 2026-11-24, in the HQ ("Long videos: 5-10 minutes on one Stoic theme"):
"Every other week, 5 minutes (free)". Brian narrates an original script that
walks through 4-6 verified quotes (Marcus Aurelius, Seneca, Epictetus) over
painted scenes in the channel's look, with chapters. No new cost: the free
Cloudflare painting allowance (at night), the ElevenLabs Starter characters
the script fits in, the approved music bed.

    python3 scripts/long_form.py script [--theme anger] [--from FILE]   # write/validate data/long_form/<date>.json
    python3 scripts/long_form.py gate [--date D] [--force]              # prints run=true|false (every other Sunday, or a written script not yet uploaded)
    python3 scripts/long_form.py ready [--gh-output]                    # render=true when the waiting script's scenes are all cached
    python3 scripts/long_form.py paint [--limit N] [--force]            # paint the stills (spare allowance only), into the cache
    python3 scripts/long_form.py paint-status [--gh-output]             # unfinished=true while the next long video lacks paintings (wallpapers yield)
    python3 scripts/long_form.py render [--out DIR]                     # voice + stills -> long_form.mp4, thumbnail
    python3 scripts/long_form.py upload [--out DIR]                     # YouTube, PRIVATE until the owner says yes
    python3 scripts/long_form.py rerender --date D [--out DIR] [--no-upload]  # cut an uploaded video again (voice + stills from cache) -> a NEW private preview
    python3 scripts/long_form.py approve [--redo]                       # the owner's answer to the preview card

THE FIRST ONE IS A PRIVATE PREVIEW. `upload` is PRIVATE unless
data/long_form/state.json says "public_after_approval": true, which only
`approve` (run when the owner taps "Publish it" on the HQ card) sets. The first
upload also files an HQ ask card (`long-form-preview`) carrying the video's link.

THE WORDS: the narration is original; the quotes are copied verbatim from the
shelf (data/edit_quotes.json, itself checked against data/sources/) and every
script is validated with scripts/validate_quotes.py's checks before it can be
voiced (`validate_script`). The voice costs ElevenLabs characters: `render`
stops plainly when the month's characters cannot cover the script.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

DIR = ROOT / "data" / "long_form"
STATE = DIR / "state.json"
W, H = 1920, 1080
SHOT_SECONDS = 9.0                       # one painting per ~9 s
GAP = 0.55                               # silence between parts (s)
MIN_WORDS, MAX_WORDS, MAX_CHARS = 650, 750, 4500
MIN_QUOTES, MAX_QUOTES = 4, 6
MIN_SCENES = 30
MUSIC_VOLUME = 0.10                      # a low bed under the voice (ducked further by the sidechain, lifted at the cards)
MAX_SHOT = 5.5                           # the longest cut (doctrine 7); see long_form_edit
ANCHOR = dt.date(2026, 11, 29)           # the first long-video Sunday; then every 14 days
THEMES = ["anger", "discipline", "letting go", "fear", "time", "control", "resilience", "ego"]
CARD_RED = "EF3B2D"
PARCHMENT = "F4EAD8"
GOLD = "F3BF4C"
PAINT_SIZE = "1920x1088"                 # the model's multiple-of-16 landscape (scripts/wallpapers.py desktop)


# ------------------------------------------------------------------ the calendar
def serves_sunday(day: dt.date) -> dt.date:
    """The Sunday a run on `day` is for: Friday and Saturday (night painting) and
    Sunday itself all serve that weekend's Sunday."""
    return day + dt.timedelta(days=(6 - day.weekday()) % 7)


def is_long_week(day: dt.date) -> bool:
    """Every other Sunday, from ANCHOR."""
    sun = serves_sunday(day)
    return ((sun - ANCHOR).days // 7) % 2 == 0 and (sun - ANCHOR).days >= 0


# ------------------------------------------------------------------ state
def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"public_after_approval": False, "first_preview_sent": False, "uploaded": []}


def save_state(st: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def privacy(st: dict | None = None) -> str:
    """PRIVATE until the owner has approved a long video."""
    return "public" if (st if st is not None else load_state()).get("public_after_approval") else "private"


# ------------------------------------------------------------------ the script
def spoken_parts(script: dict) -> list[str]:
    return [(p.get("text") if p.get("kind") == "narration" else p.get("quote", "")) for p in script["parts"]]


def spoken_text(script: dict) -> str:
    return " ".join(spoken_parts(script))


def quotes_of(script: dict) -> list[dict]:
    return [p for p in script["parts"] if p.get("kind") == "quote"]


def validate_script(script: dict) -> list[str]:
    """Everything that must hold before a script is voiced. [] = good."""
    import validate_quotes as vq
    import shelf
    out: list[str] = []
    text = spoken_text(script)
    words, chars = len(text.split()), len(text)
    if not MIN_WORDS <= words <= MAX_WORDS:
        out.append(f"narration is {words} words (need {MIN_WORDS}-{MAX_WORDS})")
    if chars > MAX_CHARS:
        out.append(f"narration is {chars} characters (limit {MAX_CHARS}: the ElevenLabs Starter budget)")
    qs = quotes_of(script)
    if not MIN_QUOTES <= len(qs) <= MAX_QUOTES:
        out.append(f"{len(qs)} quotes (need {MIN_QUOTES}-{MAX_QUOTES})")
    for p in qs:
        r = vq.check(p.get("quote", ""), p.get("author", ""))
        if r != "ok":
            out.append(f"quote not verbatim in its source ({r}): {p.get('quote', '')[:60]}")
        c = vq.check_citation(p.get("quote", ""), p.get("author", ""), p.get("citation", ""))
        if c.startswith("WRONG") or not p.get("citation"):
            out.append(f"citation {p.get('citation')!r}: {c}")
        for k in (p.get("key") or "").split("|"):
            if k and k.lower() not in p.get("quote", "").lower():
                out.append(f"key words {k!r} are not in the quote")
    chapters = [p for p in script["parts"] if p.get("chapter")]
    if len(chapters) < 3 or not script["parts"] or not script["parts"][0].get("chapter"):
        out.append("chapters: need 3 or more, the first on the opening part (YouTube needs 0:00)")
    if len(script.get("title", "")) > 90 or not script.get("title"):
        out.append("title: 1-90 characters")
    scenes = script.get("scenes") or []
    if len(scenes) < MIN_SCENES:
        out.append(f"{len(scenes)} scenes (need at least {MIN_SCENES}: one per ~{SHOT_SECONDS:.0f} s)")
    for s in scenes:
        for pr in shelf.scene_problems({"scenes": [s]}):
            if "shots, got" not in pr:
                out.append(f"scene {s[:40]!r}: {pr}")
    return out


def write_script(script: dict, day: dt.date | None = None) -> Path:
    problems = validate_script(script)
    if problems:
        raise ValueError("script rejected:\n  " + "\n  ".join(problems))
    DIR.mkdir(parents=True, exist_ok=True)
    p = DIR / f"{script.get('date') or (day or dt.date.today()).isoformat()}.json"
    p.write_text(json.dumps(script, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def shelf_quotes(theme: str, limit: int = 12) -> list[dict]:
    """Verified shelf quotes on a theme (data/edit_quotes.json), the three authors only."""
    try:
        shelf_data = json.loads((ROOT / "data" / "edit_quotes.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    ok = ("Marcus Aurelius", "Seneca", "Epictetus")
    return [q for q in shelf_data if q.get("theme") == theme and q.get("author") in ok][:limit]


def next_theme(done: list[str] | None = None) -> str:
    done = done if done is not None else [s.get("theme") for s in (load_state().get("scripts") or [])]
    for t in THEMES:
        if t not in done:
            return t
    return THEMES[0]


def generate_script(theme: str, day: dt.date, chat=None) -> dict:
    """The crew writes the next script from the quote shelf (an LLM call, then validate)."""
    import llm
    chat = chat or llm.chat
    qs = shelf_quotes(theme)
    if len(qs) < MIN_QUOTES:
        raise ValueError(f"the shelf has only {len(qs)} {theme} quotes")
    doctrine = (ROOT / "data" / "doctrine.md").read_text(encoding="utf-8")[:6000]
    system = ("You write a 5-minute YouTube video script for a Stoicism channel. The narrator speaks to ONE man "
              "(18-34, self-improvement, feels behind). Calm, direct, concrete, never insulting. Reply with JSON only.")
    user = (f"Theme: {theme}.\nDoctrine:\n{doctrine}\n\nQuote shelf (choose 4-6 of these; I copy them in myself, "
            "give only their ids): " + json.dumps([{"id": q["id"], "quote": q["quote"], "author": q["author"]} for q in qs])
            + f"\n\nReturn JSON: {{\"title\": ..., \"lead\": ..., \"tags\": [...], \"thumbnail_text\": ..., "
              f"\"parts\": [{{\"kind\":\"narration\",\"text\":..., \"chapter\": optional title}} or "
              f"{{\"kind\":\"quote\",\"id\":<shelf id>,\"key\":\"1-3 key words from the quote, pipe separated\"}}], "
              f"\"scenes\": [{MIN_SCENES + 6} shots, each ONE paintable picture in ancient Rome with a named light "
              f"source, using {{man}} {{marcus}} {{seneca}} {{epictetus}} for people, no negations, no style words]}}. "
              f"Original narration of {MIN_WORDS + 30}-{MAX_WORDS - 30} words in total including the quotes, "
              f"under {MAX_CHARS - 300} characters, the first part opens a chapter, 4-6 chapters.")
    raw = chat(system, user, 6000, feature="longform")
    data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
    by_id = {q["id"]: q for q in qs}
    parts = []
    for p in data["parts"]:
        if p.get("kind") == "quote":
            q = by_id[p["id"]]
            parts.append({"kind": "quote", "quote": q["quote"], "author": q["author"],
                          "citation": q["citation"], "key": p.get("key", "")})
        else:
            parts.append({k: p[k] for k in ("kind", "text", "chapter") if k in p})
    return {"date": day.isoformat(), "theme": theme, "title": data["title"], "lead": data.get("lead", ""),
            "tags": data.get("tags", []), "thumbnail": {"text": data.get("thumbnail_text", theme.upper()),
                                                        "scene": data["scenes"][0]},
            "parts": parts, "scenes": data["scenes"]}


def current_script_path() -> Path | None:
    """The oldest script not yet uploaded."""
    done = {u.get("date") for u in load_state().get("uploaded", [])}
    for p in sorted(DIR.glob("2*.json")):
        if p.stem not in done:
            return p
    return None


def unfinished_preview_path(st: dict | None = None) -> Path | None:
    """The script of the CURRENT private preview while the owner has not approved it and its cut
    still leans on neighbouring paintings (no `complete` mark). It was uploaded, so
    `current_script_path` skips it; the nightly paint (spare window only) goes on painting its
    missing scenes and the run that finishes them re-renders it. Never a script the owner approved."""
    st = st if st is not None else load_state()
    if st.get("public_after_approval"):
        return None
    cur = st.get("current_preview") or {}
    if not cur.get("date") or cur.get("complete"):
        return None
    p = DIR / f"{cur['date']}.json"
    return p if p.exists() else None


def paintable_script_path() -> Path | None:
    """What the nightly paint works on: the script waiting for its first upload, else the
    unapproved preview that is still short of paintings."""
    return current_script_path() or unfinished_preview_path()


# ------------------------------------------------------------------ the voice
def voice_check(script: dict, remaining: int | None) -> tuple[bool, str]:
    """Can the month's ElevenLabs characters cover this script? Plainly no when unknown."""
    need = len(spoken_text(script)) + 200
    if remaining is None:
        return False, "cannot read the ElevenLabs balance; not spending on the voice"
    if remaining < need:
        return False, f"ElevenLabs has {remaining} characters left this month, the script needs about {need}: stopping"
    return True, f"ElevenLabs budget ok ({remaining} characters left, need about {need})"


def _take_key(text: str) -> str:
    import hashlib
    import tts
    return hashlib.sha1(json.dumps({"v": "lf1", "voice": tts._EL_VOICE_ID, "model": tts._EL_MODEL,
                                    "text": text.strip()}, sort_keys=True).encode("utf-8")).hexdigest()


def _take_dir() -> Path | None:
    import tts
    return tts._voice_cache_dir()


def load_take(text: str, out: Path) -> list | None:
    """A part's voice take and its word timings from the voice cache (None = not there)."""
    import tts
    d = _take_dir()
    if d is None:
        return None
    key = _take_key(text)
    try:
        mp3, meta = d / f"lf_{key}.mp3", d / f"lf_{key}.json"
        if not (mp3.exists() and meta.exists()):
            return None
        words = [(w, float(x), float(y)) for w, x, y in json.loads(meta.read_text(encoding="utf-8"))["words"]]
        if not words or tts._audio_duration(mp3) < 0.5:
            return None
        import shutil
        shutil.copyfile(mp3, out)
        return words
    except Exception as e:  # noqa: BLE001  a bad entry is a miss
        print(f"long-form: voice cache unreadable ({e})")
        return None


def save_take(text: str, f: Path, words: list) -> None:
    d = _take_dir()
    if d is None or not words:
        return
    try:
        import shutil
        key = _take_key(text)
        shutil.copyfile(f, d / f"lf_{key}.mp3")
        (d / f"lf_{key}.json").write_text(json.dumps({"words": [[w, a, b] for w, a, b in words]}), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"long-form: could not keep the voice take ({e})")


def voice_cached(script: dict) -> bool:
    """Is every part's narration (audio AND word timings) in the voice cache? Then voicing it spends
    no ElevenLabs characters."""
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        return all(load_take(text, Path(t) / "x.mp3") for text in spoken_parts(script))


def narrate(script: dict, work: Path, synth=None) -> dict:
    """Voice every part (one request each, or its cached take), join them with a short gap.
    Returns {audio, starts, ends, duration, words: [[(word, start, end)] per part, part-relative]}.
    Each take and its word timings are kept in the voice cache, so a re-render spends nothing."""
    import tts
    import proc
    synth = synth or (lambda text, out: tts._synthesize_elevenlabs(text, out, tts._EL_VOICE_ID))
    work.mkdir(parents=True, exist_ok=True)
    files, durs, words = [], [], []
    for i, text in enumerate(spoken_parts(script)):
        f = work / f"voice_{i:02d}.mp3"
        got = load_take(text, f)
        if got is None:
            res = synth(text, f)
            got = list(res[1]) if isinstance(res, tuple) and len(res) > 1 and res[1] else []
            save_take(text, f, got)
        else:
            print(f"long-form: part {i}: narration from the cache (no characters spent)")
        files.append(f)
        words.append(got)
        durs.append(tts._audio_duration(f))
    starts, t = [], 0.0
    for d in durs:
        starts.append(round(t, 3))
        t += d + GAP
    ins, fl = [], []
    for i, f in enumerate(files):
        ins += ["-i", str(f)]
        fl.append(f"[{i}:a]aresample=44100,apad=pad_dur={GAP}[a{i}]")
    graph = ";".join(fl) + ";" + "".join(f"[a{i}]" for i in range(len(files))) + f"concat=n={len(files)}:v=0:a=1[out]"
    out = work / "narration.m4a"
    proc.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", graph, "-map", "[out]",
              "-c:a", "aac", "-b:a", "192k", str(out)], check=True, capture_output=True, timeout=600)
    return {"audio": out, "starts": starts, "ends": [round(s + d, 3) for s, d in zip(starts, durs)], "duration": round(t, 3),
            "words": words}


def chapters_from(script: dict, starts: list[float]) -> list[tuple[float, str]]:
    return [(starts[i], p["chapter"]) for i, p in enumerate(script["parts"]) if p.get("chapter")]


def stamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def description(script: dict, chapters: list[tuple[float, str]]) -> str:
    import promo
    lines = [f"{stamp(t)} {title}" for t, title in chapters]
    quotes = "\n".join(f"- {q['author']}, {q['citation']}" for q in quotes_of(script))
    return (f"{script.get('lead', '')}\n\nChapters\n" + "\n".join(lines)
            + f"\n\nWords quoted in this video\n{quotes}\n" + promo.description_block()
            + "\n\n#Stoicism #MarcusAurelius #Seneca #Epictetus")


# ------------------------------------------------------------------ the pictures
def shot_plan(duration: float) -> list[float]:
    """The PAINTING plan: one painting per ~9 s (what the nights paint and cache). The cut is
    finer (plan_cuts: <= MAX_SHOT s), and reuses these paintings."""
    n = max(1, round(duration / SHOT_SECONDS))
    return [duration / n] * n


def scene_for(script: dict, i: int) -> str:
    sc = script["scenes"]
    return sc[i % len(sc)]


def paint_shots(script: dict, n: int, limit: int | None = None, painter_fn=None) -> list[Path | None]:
    """The painted still for each of n shots (None where the allowance ran out;
    the caller reuses a neighbour)."""
    import painter
    os.environ.setdefault("REEL_PAINT_SIZE", PAINT_SIZE)
    painter_fn = painter_fn or (lambda prompt, seed, scene: painter.painted_still(prompt, seed, scene))
    out: list[Path | None] = []
    spent = 0                                  # paintings made now (a cache hit is free)
    for i in range(n):
        if limit is not None and spent >= limit:
            out.append(None)                   # tonight's share is done; the next night continues
            continue
        scene = scene_for(script, i)
        prompt = painter.build_prompt(scene)
        seed = painter.seed_for(scene, "longform:" + script.get("date", ""), i, True)
        got = painter_fn(prompt, seed, scene)
        if got and not got.get("cached"):
            spent += 1
        out.append(Path(got["path"]) if got and got.get("path") else None)
    return out


def shot_count(script: dict) -> int:
    """How many paintings the narration needs (one per ~9 s at 2.4 words a second)."""
    return max(1, round((len(spoken_text(script).split()) / 2.4) / SHOT_SECONDS))


def cached_still(prompt: str, seed) -> Path | None:
    """The painting already in the still cache for this prompt and seed (any model
    of the chain), or None. Never paints, never spends a neuron."""
    import imagegen
    os.environ.setdefault("REEL_PAINT_SIZE", PAINT_SIZE)
    cache = imagegen.still_cache_dir()
    if not cache:
        return None
    for model in imagegen.paint_models():
        w, h = imagegen.paint_size(model)
        hit = imagegen._cache_lookup(cache, imagegen.still_key(model, prompt, seed, w, h))
        if hit:
            return hit
    return None


def _cached_only(prompt: str, seed, scene: str) -> dict | None:
    hit = cached_still(prompt, seed)
    return {"path": str(hit), "cached": True} if hit else None


def unpainted(script: dict) -> tuple[int, int]:
    """(scenes with no painting in the cache yet, scenes the video needs)."""
    import painter
    n = shot_count(script)
    missing = 0
    for i in range(n):
        scene = scene_for(script, i)
        seed = painter.seed_for(scene, "longform:" + script.get("date", ""), i, True)
        if not cached_still(painter.build_prompt(scene), seed):
            missing += 1
    return missing, n


def paint_unfinished(today: dt.date | None = None) -> tuple[bool, str]:
    """Is the next due long video unfinished? Wallpapers yield to it (a long video needs
    ~37 scenes, ~7,700 neurons: more than one night's spare, and its paint run goes on to
    render and upload the moment the last scene is cached). True while a script is written
    and not yet uploaded, or, on the Monday and Tuesday of a long-video week, while its
    script is still to be written (it is written on the first nights, then painted). A
    script still missing on Wednesday is not coming (2026-12-11: no AI credit to write it,
    and the wallpapers had waited a whole week for it), so the wallpapers go ahead. It
    never reads the still cache: the wallpapers run restores its own cache, not the long
    video's."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    path = current_script_path()
    if path:
        return True, f"the long video {path.stem} is written and not uploaded yet"
    prev = unfinished_preview_path()
    if prev:
        return True, f"the long video {prev.stem} is an unapproved preview still short of paintings"
    if is_long_week(today) and today.weekday() != 6:
        if today.weekday() <= 1:                       # Monday, Tuesday
            return True, "a long video is due this week and its script is not written yet"
        return False, "the long video's script was not written by Wednesday: the wallpapers go ahead"
    return False, "no long video is waiting for paintings"


def fill_gaps(stills: list[Path | None]) -> list[Path]:
    """A shot with no painting reuses the nearest painted one (never a failure)."""
    have = [i for i, s in enumerate(stills) if s]
    if not have:
        raise RuntimeError("no painted stills at all: the free painting allowance is used up; try tomorrow night")
    return [stills[min(have, key=lambda j: abs(j - i))] for i in range(len(stills))]


# ------------------------------------------------------------------ the picture graph
def quote_card(part: dict, out: Path) -> Path:
    """The quote set in the v2 type for a 16:9 frame: serif, key words in red, a gold author line."""
    from PIL import Image, ImageDraw, ImageFont
    import textwrap
    fonts = ROOT / "assets" / "fonts" / "ttf"
    regular = ImageFont.truetype(str(fonts / "CormorantGaramond-Bold.ttf"), 76)
    italic = ImageFont.truetype(str(fonts / "CormorantGaramond-BoldItalic.ttf"), 76)
    author = ImageFont.truetype(str(fonts / "Cinzel-SemiBold.ttf"), 34)
    keys = [k.strip().lower() for k in (part.get("key") or "").split("|") if k.strip()]
    quote = part["quote"]
    red = [False] * len(quote)
    for k in keys:
        s = quote.lower().find(k)
        if s >= 0:
            for j in range(s, s + len(k)):
                red[j] = True
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 250, W, H - 250], fill=(8, 6, 4, 150))
    lines = textwrap.wrap(quote, width=38)
    lh = 92
    y = H // 2 - (len(lines) * lh) // 2 - 30
    pos = 0
    for line in lines:
        # the line's characters keep their index into `quote` so the red mask lines up
        start = quote.index(line, pos)
        pos = start + len(line)
        width = sum(d.textlength(c, font=italic if red[start + k] else regular) for k, c in enumerate(line))
        x = (W - width) / 2
        for k, c in enumerate(line):
            f = italic if red[start + k] else regular
            d.text((x, y), c, font=f, fill="#" + (CARD_RED if red[start + k] else PARCHMENT))
            x += d.textlength(c, font=f)
        y += lh
    tag = f"{part['author'].upper()}  ·  {part['citation'].split(',')[0].upper()}"
    tw = d.textlength(tag, font=author)
    d.text(((W - tw) / 2, y + 24), tag, font=author, fill="#" + GOLD)
    img.save(out)
    return out


def video_graph(n_shots: int, shot_dur: list[float], cards: list[tuple[float, float]], trans: list[float] | None = None,
                flips: list[bool] | None = None, ass: str | None = None, fontsdir: str | None = None,
                total: float | None = None) -> str:
    """The filter graph: n looped stills (inputs 0..n-1) each with its own camera move, joined,
    graded and bloomed, then the quote cards (inputs n..) faded over their spoken ranges, then the
    captions/cards/end card (an .ass file) and a fade in/out -> [vout].

    `shot_dur` are the input clips' lengths; `trans[k]` is the overlap between shot k and k+1
    (a crossfade inside a part, a dip to dark between parts: > FADE). Without `trans` the shots are
    simply joined (the old hard cut)."""
    import painter
    import long_form_edit as lfe
    seg = []
    for i in range(n_shots):
        frames = max(2, round(shot_dur[i] * 30))
        flip = "hflip," if flips and flips[i] else ""
        seg.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},{flip}"
                   f"setsar=1,fps=30,trim=0:end={shot_dur[i]:.3f},setpts=PTS-STARTPTS,"
                   f"{painter.motion_filter(i, frames)},format=yuv420p[s{i}]")
    if trans and n_shots > 1:
        acc, last = shot_dur[0], "s0"
        for k in range(n_shots - 1):
            x = trans[k]
            kind = "fadeblack" if x > lfe.FADE + 1e-6 else "fade"
            seg.append(f"[{last}][s{k + 1}]xfade=transition={kind}:duration={x:.3f}:offset={acc - x:.3f}[x{k}]")
            acc = acc - x + shot_dur[k + 1]
            last = f"x{k}"
        seg.append(f"[{last}]null[raw]")
    else:
        seg.append("".join(f"[s{i}]" for i in range(n_shots)) + f"concat=n={n_shots}:v=1[raw]")
    seg.append(f"[raw]{','.join(painter.grade_parts(0.0, 0.0))}[graded]")
    seg.append(painter.enhance_graph("graded", "enh"))
    last = "enh"
    for k, (a, b) in enumerate(cards):
        idx = n_shots + k
        seg.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d=0.5:alpha=1,fade=t=out:st={max(0.0, b - a - 0.5):.2f}:d=0.5:alpha=1,"
                   f"setpts=PTS+{a:.3f}/TB[c{k}]")
        seg.append(f"[{last}][c{k}]overlay=enable='between(t,{a:.3f},{b:.3f})':eof_action=pass[o{k}]")
        last = f"o{k}"
    tail = []
    if ass:
        tail.append(f"ass='{_filter_path(ass)}'" + (f":fontsdir='{_filter_path(fontsdir)}'" if fontsdir else ""))
    if total:
        tail.append("fade=t=in:st=0:d=0.6")
        tail.append(f"fade=t=out:st={max(0.0, total - 1.5):.2f}:d=1.5")
    tail.append("format=yuv420p")
    seg.append(f"[{last}]{','.join(tail)}[vout]")
    return ";".join(seg)


def _filter_path(p) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def thumbnail(script: dict, still: Path, out: Path) -> Path:
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance
    img = Image.open(still).convert("RGB")
    img = ImageEnhance.Brightness(img.resize((1280, 720))).enhance(0.8)
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "ttf" / "Anton-Regular.ttf"), 150)
    text = script.get("thumbnail", {}).get("text") or script["title"].split(":")[0]
    words = text.upper().split()
    mid = (len(words) + 1) // 2
    lines = [" ".join(words[:mid]), " ".join(words[mid:])] if len(words) > 1 else [text.upper()]
    y = 720 - 60 - 160 * len(lines)
    for line in lines:
        d.text((60, y), line, font=f, fill="#" + PARCHMENT, stroke_width=8, stroke_fill="black")
        y += 160
    img.save(out, quality=88)
    return out


# ------------------------------------------------------------------ render / upload
def cmd_render(a) -> int:
    path = current_script_path()
    if not path:
        done = load_state().get("uploaded", [])
        if done:
            # A backup render slot after the week's upload (GitHub drops and
            # delays scheduled runs, so Sunday has four): nothing to do.
            print(f"long-form: nothing to render: {done[-1].get('date')} is already uploaded")
            return 0
        print("long-form: no script waiting (run `script` first)")
        return 1
    return render_script(path, Path(a.out))


def render_script(path: Path, out: Path) -> int:
    """Voice (or the cached takes), stills (cached only: never paints), the edit, mastering,
    thumbnail, meta.json. Used by `render` and `rerender`."""
    import proc
    import tts
    import master
    import long_form_edit as lfe
    script = json.loads(path.read_text(encoding="utf-8"))
    bad = validate_script(script)
    if bad:
        print("long-form: the script is invalid:\n  " + "\n  ".join(bad))
        return 1
    if voice_cached(script):
        print("long-form: every part's narration and word timings are in the voice cache: no ElevenLabs characters spent")
    else:
        ok, why = voice_check(script, tts._el_credits_remaining() if tts._EL_KEY else None)
        print(f"long-form: {why}")
        if not ok:
            return 1
    out.mkdir(parents=True, exist_ok=True)
    voice = narrate(script, out)
    total = round(voice["duration"] + lfe.END_SECONDS, 2)      # the narration, then the end card
    # The Sunday render NEVER paints in the day (the allowance belongs to the Shorts): only
    # what the nights cached; a scene still unpainted gets the nearest painted picture.
    n_paint = shot_count(script)
    got = paint_shots(script, n_paint, painter_fn=_cached_only)
    lacking = sum(1 for g in got if not g)
    if lacking:
        print(f"long-form: {lacking} of {len(got)} scenes fell back to a neighbouring painting "
              "(not in the cache; the render does not paint)")
    base = fill_gaps(got)
    plan = lfe.plan_cuts(voice, total)
    picks = lfe.assign_stills(base, len(plan["cuts"]))
    bounds = lfe.part_bounds(voice, total)
    chunks = lfe.caption_plan(script, voice)
    cards_ass = lfe.part_cards(script, voice, bounds)
    end = (round(voice["duration"] + 0.6, 2), total - 0.2)
    ass = out / "long_form.ass"
    ass.write_text(lfe.build_ass(chunks, cards_ass, end), encoding="utf-8")
    print(f"long-form: {len(chunks)} caption chunks, {len(cards_ass)} part cards, {len(picks)} shots "
          f"(longest cut {max(b - a for a, b, _ in plan['cuts']):.1f} s)")
    cards = []
    inputs = []
    for i, (s, _) in enumerate(picks):
        inputs += ["-loop", "1", "-framerate", "30", "-t", f"{plan['lengths'][i]:.3f}", "-i", str(s)]
    for i, p in enumerate(script["parts"]):
        if p.get("kind") == "quote":
            png = quote_card(p, out / f"card_{i:02d}.png")
            a0, b0 = voice["starts"][i], voice["ends"][i] + 0.4
            cards.append((a0, b0))
            inputs += ["-loop", "1", "-framerate", "30", "-t", f"{b0 - a0 + 0.1:.3f}", "-i", str(png)]
    audio_in = len(picks) + len(cards)
    music = _music(out, total)
    inputs += ["-i", str(voice["audio"])]
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        lifts = [(c["start"] - 1.2, c["end"]) for c in cards_ass] + [(end[0] - 0.5, total)]
        a_graph = lfe.music_graph(str(audio_in), str(audio_in + 1), MUSIC_VOLUME, total, lifts)
    else:
        a_graph = f"[{audio_in}:a]aresample=44100,apad=whole_dur={total:.2f},atrim=0:{total:.2f}[aout]"
    video = out / "long_form.mp4"
    graph = video_graph(len(picks), plan["lengths"], cards, trans=plan["trans"], flips=[f for _, f in picks],
                        ass=str(ass), fontsdir=str(ROOT / "assets" / "fonts" / "ttf"), total=total) + ";" + a_graph
    proc.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
              "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(video)],
             check=True, capture_output=True, timeout=3000)
    print("long-form: mastering to -14 LUFS:", master.master(video))
    thumbnail(script, base[0], out / "thumbnail.jpg")
    chs = chapters_from(script, voice["starts"])
    (out / "meta.json").write_text(json.dumps({
        "script": path.name, "title": script["title"], "tags": script.get("tags", []),
        "description": description(script, chs), "chapters": [[t, c] for t, c in chs],
        "duration": total}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"long-form: rendered {video} ({total / 60:.1f} min, {len(picks)} shots)")
    return 0


# ------------------------------------------------------------------ re-render an uploaded video
def rerender_script_path(date: str) -> Path | None:
    """The script of a given date (a video that was already uploaded is still a script on disk)."""
    p = DIR / f"{date}.json"
    return p if p.exists() else None


def record_preview(st: dict, date: str, res: dict) -> dict:
    """File a re-rendered private upload as the CURRENT preview. Earlier uploads stay listed
    (never deleted here: the owner deletes them in YouTube Studio)."""
    st.setdefault("previews", [])
    if not st["previews"]:
        for u in st.get("uploaded", []):
            if u.get("date") == date:
                st["previews"].append({"date": date, "video_id": u["video_id"], "cut": 1})
    cut = max([p.get("cut", 1) for p in st["previews"] if p.get("date") == date] or [0]) + 1
    entry = {"date": date, "video_id": res["video_id"], "url": res["url"], "cut": cut,
             "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    st["previews"].append(entry)
    st["current_preview"] = entry
    return entry


def preview_ask_id(cut: int) -> str:
    return "long-form-preview" if cut <= 1 else f"long-form-preview-{cut}"


def file_rerender_card(st: dict, entry: dict, title: str) -> None:
    """The HQ card for the new cut (a fresh card, like the first one); the card of the cut it
    replaces is closed with a pointer to the new video."""
    import hq_outbox
    card = preview_card(title, entry["url"])
    card["title"] = f"Long video, new cut {entry['cut']}: publish it?"
    card["pitch"] = (f"The long video is cut again, with captions that follow Brian word by word, motion on every shot, "
                     f"soft crossfades, a title card at each part and an end card. PRIVATE preview: {entry['url']}")
    card["why"] = "Nothing goes public until you say so. The first cut stays private on the channel until you delete it."
    for prev in st.get("previews", []):
        if prev.get("date") == entry["date"] and prev.get("cut", 1) < entry["cut"]:
            hq_outbox.append({"ask": preview_ask_id(prev.get("cut", 1)), "closed": True, "status": "answered",
                              "outcome": f"Replaced by cut {entry['cut']}: {entry['url']}"})
    hq_outbox.append({"ask": preview_ask_id(entry["cut"]), "create": card})


def cmd_rerender(a) -> int:
    """Cut an already uploaded video again: voice and stills from the cache (never paints), then a
    NEW private upload recorded as the current preview in the state, and its HQ card."""
    path = rerender_script_path(a.date)
    if not path:
        print(f"long-form: no script for {a.date} in data/long_form/")
        return 1
    out = Path(a.out)
    rc = render_script(path, out)
    if rc or a.no_upload:
        return rc
    import publish
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    res = publish.publish_longform(out / "long_form.mp4", meta["title"], meta["description"], meta["tags"], privacy="private")
    thumb = out / "thumbnail.jpg"
    if thumb.exists():
        publish.set_thumbnail(res["video_id"], thumb)
    st = load_state()
    entry = record_preview(st, a.date, res)
    try:
        if not unpainted(json.loads(path.read_text(encoding="utf-8")))[0]:
            entry["complete"] = True   # every scene painted: the nightly paint has nothing left here
    except Exception as e:  # noqa: BLE001
        print(f"long-form: cannot count the scenes ({e}): the preview stays unfinished")
    file_rerender_card(st, entry, meta["title"])
    save_state(st)
    print(f"long-form: re-rendered {a.date}: new PRIVATE preview (cut {entry['cut']}): {res['url']}")
    return 0


def preview_card(title: str, url: str) -> dict:
    """The HQ ask card for the first long video (answer: publish | redo)."""
    return {"kind": "idea", "title": "First long video: publish it?",
            "pitch": f"The first long video is up as a PRIVATE preview: {url}",
            "question": f"Watch it, then tell me: publish \"{title}\" and keep the next ones public, or change it first?",
            "why": "Nothing goes public until you say so.", "crew": "review", "order": 0,
            "needsYou": True, "cost": "Free", "impact": "high",
            "options": [{"id": "publish", "label": "Publish it", "hint": "makes this video public; later ones go public by themselves"},
                        {"id": "redo", "label": "Change it first", "hint": "tell me what to change in the HQ"}]}


def file_preview_card(title: str, url: str) -> None:
    import hq_outbox
    hq_outbox.append({"ask": "long-form-preview", "create": preview_card(title, url)})


def cmd_upload(a) -> int:
    import publish
    out = Path(a.out)
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    video = out / "long_form.mp4"
    st = load_state()
    mode = privacy(st)
    res = publish.publish_longform(video, meta["title"], meta["description"], meta["tags"], privacy=mode)
    thumb = out / "thumbnail.jpg"
    if thumb.exists():
        publish.set_thumbnail(res["video_id"], thumb)
    date = Path(meta["script"]).stem
    st.setdefault("uploaded", []).append({"date": date, "video_id": res["video_id"], "privacy": mode})
    st.setdefault("scripts", []).append({"date": date, "theme": json.loads((DIR / meta["script"]).read_text())["theme"]})
    if mode == "private" and not st.get("current_preview"):
        entry = {"date": date, "video_id": res["video_id"], "url": res["url"], "cut": 1}
        st["current_preview"] = entry
        st.setdefault("previews", []).append(entry)
    if not st.get("first_preview_sent") and mode == "private":
        file_preview_card(meta["title"], res["url"])
        st["first_preview_sent"] = True
    save_state(st)
    print(f"long-form: uploaded {mode}: {res['url']}")
    return 0


def cmd_approve(a) -> int:
    st = load_state()
    st["public_after_approval"] = not a.redo
    save_state(st)
    print(f"long-form: public_after_approval = {st['public_after_approval']}")
    return 0


def cmd_publish_preview(a, yt=None) -> int:
    """Owner 2026-12-04 ("Long video, new cut 2: publish it?": "go"): approve AND make the current
    private preview public through the YouTube Data API. Idempotent: once `published` is recorded
    for that video, nothing happens (no API call, no second HQ line)."""
    st = load_state()
    cur = st.get("current_preview") or {}
    vid = cur.get("video_id")
    if not vid:
        print("long-form: no current preview to publish")
        return 1
    done = st.get("published") or {}
    if done.get("video_id") == vid:
        print(f"long-form: already public ({done.get('url') or vid}); nothing to do")
        return 0
    import publish
    publish.set_privacy(vid, "public", yt=yt)
    url = cur.get("url") or f"https://youtube.com/watch?v={vid}"
    st["public_after_approval"] = True
    st["published"] = {"date": dt.date.today().isoformat(), "video_id": vid, "url": url}
    save_state(st)
    import hq_outbox
    hq_outbox.append({"who": "Claude", "kind": "done", "text": f"The long video is public: {url}"})
    print(f"long-form: public: {url}")
    return 0


def _music(work: Path, seconds: float) -> Path | None:
    try:
        import csv
        import edit_music
        rows = list(csv.DictReader(open(ROOT / "data" / "posts.csv", encoding="utf-8")))
        t = edit_music.pick(rows, dt.date.today().isoformat())
        return edit_music.fetch(t, work / "music.m4a", seconds + 5) if t else None
    except Exception as e:  # noqa: BLE001
        print(f"long-form: no music bed ({e})")
        return None


def may_write_script(day: dt.date, st: dict | None = None) -> tuple[bool, str]:
    """A NEW script is written only in a long-video week, and not once that week's video is
    already uploaded (the Sunday backup slots run after the upload). The catch-up rule
    (paint/render a script that is already waiting, any week) never writes a new one."""
    if not is_long_week(day):
        return False, "not a long-video week"
    sun = serves_sunday(day)
    for u in (st if st is not None else load_state()).get("uploaded", []):
        try:
            if serves_sunday(dt.date.fromisoformat(str(u.get("date")))) == sun:
                return False, f"this week's video ({u.get('date')}) is already uploaded"
        except ValueError:
            continue
    return True, "a long-video week"


def cmd_script(a) -> int:
    day = dt.date.today()
    if a.if_needed and current_script_path():
        print(f"long-form: a script is already waiting ({current_script_path().name})")
        return 0
    if a.if_needed and not a.force:
        ok, why = may_write_script(day)
        if not ok:
            print(f"long-form: no new script: {why}")
            return 0
    if a.src:
        script = json.loads(Path(a.src).read_text(encoding="utf-8"))
    else:
        script = generate_script(a.theme or next_theme(), day)
    p = write_script(script, day)
    print(f"long-form: wrote {p.relative_to(ROOT)} ({len(spoken_text(script).split())} words)")
    return 0


def cmd_gate(a) -> int:
    day = dt.date.fromisoformat(a.date) if a.date else dt.datetime.now(dt.timezone.utc).date()
    # A long-video week lets a NEW video start; a script that is written and not uploaded
    # runs every night (catch-up) whatever the week: the gate decides when a new one is written.
    go = bool(a.force) or is_long_week(day) or paintable_script_path() is not None
    print(f"run={'true' if go else 'false'}")
    return 0


def cmd_paint(a) -> int:
    if not a.force:
        import spare_paint
        ok, why = spare_paint.check()
        if not ok:
            print(f"long-form: not painting now: {why}")
            return 0
    path = paintable_script_path()
    if not path:
        print("long-form: no script waiting")
        return 0
    script = json.loads(path.read_text(encoding="utf-8"))
    missing, n = unpainted(script)
    if not missing:
        print(f"long-form: all {n} scenes of {path.stem} are painted (cached); nothing to paint")
        return 0
    got = paint_shots(script, n, limit=a.limit)
    left, _ = unpainted(script)
    print(f"long-form: {sum(1 for g in got if g)}/{n} stills painted or cached; {left} left for the next night")
    return 0


def cmd_ready(a) -> int:
    """After a paint run: render=true when a script is waiting and every scene is cached,
    so the same run goes on to voice, render and upload (the Sunday slots stay). For an
    unapproved preview that is short of paintings: rerender=true (+ rerender_date) once every
    scene is cached, so the same run cuts it again (a new private cut)."""
    path = current_script_path()
    ready = False
    again = ""
    if path:
        try:
            missing, n = unpainted(json.loads(path.read_text(encoding="utf-8")))
            ready = missing == 0
            print(f"long-form: {path.stem}: {n - missing}/{n} scenes painted" + (" -> render now" if ready else ""))
        except Exception as e:  # noqa: BLE001
            print(f"long-form: cannot count the scenes ({e}): not rendering")
    elif unfinished_preview_path():
        prev = unfinished_preview_path()
        try:
            missing, n = unpainted(json.loads(prev.read_text(encoding="utf-8")))
            print(f"long-form: preview {prev.stem}: {n - missing}/{n} scenes painted" + (" -> re-render now" if not missing else ""))
            if not missing:
                again = prev.stem
        except Exception as e:  # noqa: BLE001
            print(f"long-form: cannot count the scenes ({e}): not re-rendering")
    else:
        print("long-form: no script waiting: nothing to render")
    out = os.environ.get("GITHUB_OUTPUT")
    if a.gh_output and out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"render={'true' if ready else 'false'}\n")
            f.write(f"rerender={'true' if again else 'false'}\n")
            f.write(f"rerender_date={again}\n")
    return 0


def cmd_paint_status(a) -> int:
    """For wallpapers: does the next long video still need the free allowance?"""
    busy, why = paint_unfinished()
    print(f"long-form: {why}")
    out = os.environ.get("GITHUB_OUTPUT")
    if a.gh_output and out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"unfinished={'true' if busy else 'false'}\n")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("script"); s.add_argument("--theme"); s.add_argument("--from", dest="src")
    s.add_argument("--if-needed", action="store_true", help="only when no script is waiting, in a long-video week")
    s.add_argument("--force", action="store_true", help="with --if-needed: write even outside a long-video week")
    g = sub.add_parser("gate"); g.add_argument("--date"); g.add_argument("--force", action="store_true")
    p = sub.add_parser("paint"); p.add_argument("--limit", type=int); p.add_argument("--force", action="store_true")
    ps = sub.add_parser("paint-status"); ps.add_argument("--gh-output", action="store_true")
    rd = sub.add_parser("ready"); rd.add_argument("--gh-output", action="store_true")
    for name in ("render", "upload"):
        r = sub.add_parser(name); r.add_argument("--out", default=str(ROOT / "data" / "long_form" / "out"))
    rr = sub.add_parser("rerender"); rr.add_argument("--date", required=True)
    rr.add_argument("--out", default=str(ROOT / "data" / "long_form" / "out")); rr.add_argument("--no-upload", action="store_true")
    ap_ = sub.add_parser("approve"); ap_.add_argument("--redo", action="store_true")
    sub.add_parser("publish-preview")
    ns = ap.parse_args(argv)
    return {"script": cmd_script, "gate": cmd_gate, "paint": cmd_paint, "paint-status": cmd_paint_status, "ready": cmd_ready, "render": cmd_render, "rerender": cmd_rerender,
            "upload": cmd_upload, "approve": cmd_approve, "publish-preview": cmd_publish_preview}[ns.cmd](ns)


if __name__ == "__main__":
    sys.exit(main())
