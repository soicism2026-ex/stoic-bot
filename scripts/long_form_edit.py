"""The long video's edit (owner 2026-12-01: "the long form video needs some text to audio and
better edits"): burned-in captions synced word by word to Brian, a cut that never holds a
picture longer than ~6 s, soft crossfades, a dip to dark between parts, a title card at each
section, a cold open, music that ducks under the voice and lifts at the cards, and an end card.

Pure functions (no network, no painting): `scripts/long_form.py` calls them.

  caption_chunks(words)        6-9 word chunks from one narration part's word timings
  plan_cuts(voice, ...)        every shot's cut times: <= MAX_SHOT s, parts start on a dip
  assign_stills(base, k)       which painting each shot uses (a repeat is flipped, moved differently)
  build_ass(...)               the .ass file: captions, part cards, end card (the Shorts' v2 type)
  music_graph(...)             the audio filter: sidechain duck + lift at the cards
"""
from __future__ import annotations

import math

W, H = 1920, 1080
MAX_SHOT = 5.5                  # a cut is at most this long (doctrine §7: nothing holds ~13 s); with the
                                # crossfade overlap a picture is on screen <= ~6 s
FADE = 0.5                      # crossfade between shots inside a part
DIP = 0.9                       # dip to dark between parts
CAP_MIN, CAP_MAX = 6, 9         # words a caption chunk holds
CAP_GAP = 0.7                   # a silence this long ends a chunk
CAP_LINE_CHARS = 38             # past this a chunk breaks into two balanced lines
CAP_FS = 76
CAP_MARGIN_V = 92               # bottom of the caption block: inside the title-safe area (1080 - 92 = 988)
COLD_CARD_AT = 5.0              # the first part's title card, over the cold open's first picture
CARD_SECONDS = 3.2
END_SECONDS = 8.0               # the end card's tail after the last word
MUSIC_LIFT = 0.12               # added to the bed at a part card
SENTENCE_END = ".!?…”\"’)"
COMMA_END = ",;:—"
GOLD, WHITE, RED, PARCHMENT = "F3BF4C", "FFFFFF", "EF3B2D", "F4EAD8"


# ------------------------------------------------------------------ captions
def _flush(cur: list, out: list) -> None:
    if cur:
        out.append(list(cur))
        cur.clear()


def caption_chunks(words: list, gap: float = CAP_GAP) -> list[dict]:
    """Chunks of 6-9 words from one part's (word, start, end) timings: a sentence end after
    six words closes a chunk, nine words always do, a pause ends one, and a one- or
    two-word orphan joins the chunk before it."""
    groups: list[list] = []
    cur: list = []
    for w in words:
        if cur and w[1] - cur[-1][2] > gap:
            _flush(cur, groups)
        cur.append(w)
        n, last = len(cur), w[0].rstrip()[-1:]
        if n >= CAP_MAX or (n >= CAP_MIN and last in SENTENCE_END) or (n >= CAP_MAX - 1 and last in COMMA_END):
            _flush(cur, groups)
    _flush(cur, groups)
    merged: list[list] = []
    for g in groups:
        if merged and len(g) <= 2 and len(merged[-1]) + len(g) <= CAP_MAX + 2 and g[0][1] - merged[-1][-1][2] <= gap:
            merged[-1].extend(g)
        else:
            merged.append(g)
    chunks = [{"start": g[0][1], "end": g[-1][2] + 0.25, "words": g} for g in merged]
    for a, b in zip(chunks, chunks[1:]):
        a["end"] = min(a["end"], b["start"])
    return chunks


def caption_plan(script: dict, voice: dict) -> list[dict]:
    """Every caption chunk of the video, on the video's clock. Quote parts get none: the quote
    card already sets their words."""
    out = []
    for i, p in enumerate(script["parts"]):
        if p.get("kind") != "narration":
            continue
        words = [(w, s + voice["starts"][i], e + voice["starts"][i]) for w, s, e in voice["words"][i]]
        for c in caption_chunks(words):
            c["end"] = min(c["end"], voice["ends"][i] + 0.3)
            c["part"] = i
            out.append(c)
    return out


# ------------------------------------------------------------------ the cut
def part_bounds(voice: dict, total: float) -> list[float]:
    """Where each part begins: the middle of the silence before its first word (the dip to dark
    sits in that silence). The first begins at 0."""
    b = [0.0]
    for i in range(1, len(voice["starts"])):
        b.append(round((voice["ends"][i - 1] + voice["starts"][i]) / 2, 3))
    b.append(round(total, 3))
    return b


def plan_cuts(voice: dict, total: float) -> dict:
    """The shots. Returns {cuts: [(start, end, part)], trans: [duration of the transition after
    shot k], lengths: [each input clip's length, overlap included]}. A part's span is cut into
    equal shots of at most MAX_SHOT; between parts the transition is a dip to dark."""
    bounds = part_bounds(voice, total)
    cuts: list[tuple[float, float, int]] = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        n = max(1, math.ceil((b - a) / MAX_SHOT - 1e-9))
        for k in range(n):
            cuts.append((a + (b - a) * k / n, a + (b - a) * (k + 1) / n, i))
    trans = [DIP if cuts[k][2] != cuts[k + 1][2] else FADE for k in range(len(cuts) - 1)]
    lengths = []
    for k, (a, b, _) in enumerate(cuts):
        before = trans[k - 1] / 2 if k else 0.0
        after = trans[k] / 2 if k < len(trans) else 0.0
        lengths.append(round(b - a + before + after, 3))
    return {"cuts": cuts, "trans": trans, "lengths": lengths}


def assign_stills(base: list, n: int) -> list[tuple]:
    """(still, flip) for each of n shots: the painted stills spread in story order; a still used
    a second time is mirrored so it never looks like the same shot twice."""
    out, used = [], {}
    for k in range(n):
        j = min(len(base) - 1, k * len(base) // n)
        used[j] = used.get(j, 0) + 1
        out.append((base[j], used[j] % 2 == 0))
    return out


# ------------------------------------------------------------------ the type
def _c(hexrgb: str) -> str:
    h = hexrgb.lstrip("#").upper()
    return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&"


def _t(sec: float) -> str:
    cs = int(round(max(0.0, sec) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def _dlg(layer: int, a: float, b: float, style: str, text: str) -> str:
    return f"Dialogue: {layer},{_t(a)},{_t(b)},{style},,0,0,0,,{text}"


def _break_at(words: list) -> int | None:
    """Index where a long chunk breaks into two balanced lines (None = one line)."""
    texts = [w[0] for w in words]
    if len(" ".join(texts)) <= CAP_LINE_CHARS:
        return None
    best, gap = 1, 10 ** 9
    for k in range(1, len(texts)):
        d = abs(len(" ".join(texts[:k])) - len(" ".join(texts[k:])))
        if d < gap:
            best, gap = k, d
    return best


def caption_events(chunks: list[dict]) -> list[str]:
    """One event per spoken word: the word being read is gold, the rest white (the Shorts' v2
    highlight), with a soft shade under every glyph and a dark band behind the lines."""
    ev: list[str] = []
    runs: list[list[float]] = []
    for c in chunks:
        if runs and c["start"] - runs[-1][1] < 0.9:
            runs[-1][1] = c["end"]
        else:
            runs.append([c["start"], c["end"]])
    for a, b in runs:                       # one band per run of chunks, never flickering between them
        ev.append(_dlg(0, a, b, "CapShade",
                       "{\\an7\\pos(-300,780)\\p1\\bord0\\shad0\\blur90\\1c&H000000&\\1a&H98&\\fad(250,250)}"
                       "m 0 0 l 2520 0 2520 330 0 330{\\p0}"))
    for c in chunks:
        words = c["words"]
        brk = _break_at(words)
        for k, (w, s, e) in enumerate(words):
            a = c["start"] if k == 0 else s
            b = words[k + 1][1] if k + 1 < len(words) else c["end"]
            if b <= a:
                continue
            plain, lit = [], []
            for j, (t, _, _) in enumerate(words):
                sep = ("\\N" if j == brk else " ") if j else ""
                plain.append(sep + _esc(t))
                lit.append(sep + (f"{{\\1c{_c(GOLD)}}}{_esc(t)}{{\\1c{_c(WHITE)}}}" if j == k else _esc(t)))
            fi, fo = (120 if k == 0 else 0), (120 if k == len(words) - 1 else 0)
            fade = f"\\fad({fi},{fo})" if fi or fo else ""
            ev.append(_dlg(1, a, b, "CapShade", f"{{\\an2\\q2\\bord0\\shad0\\blur7\\1c&H000000&\\1a&H60&"
                                               f"\\pos(960,{H - CAP_MARGIN_V + 5}){fade}}}" + "".join(plain)))
            ev.append(_dlg(2, a, b, "Cap", f"{{\\an2\\q2\\pos(960,{H - CAP_MARGIN_V}){fade}}}" + "".join(lit)))
    return ev


def card_events(cards: list[dict]) -> list[str]:
    """A part card: PART n in gold, the heading in spaced parchment capitals, on a soft dark band."""
    ev = []
    for c in cards:
        a, b = c["start"], c["end"]
        ev.append(_dlg(0, a, b, "CapShade",
                       "{\\an7\\pos(-300,360)\\p1\\bord0\\shad0\\blur80\\1c&H000000&\\1a&H90&\\fad(450,450)}"
                       "m 0 0 l 2520 0 2520 360 0 360{\\p0}"))
        ev.append(_dlg(1, a, b, "CardHead", f"{{\\an5\\pos(960,498)\\blur8\\1c&H000000&\\1a&H50&\\fad(450,450)}}"
                                           f"{_esc(c['heading'].upper())}"))
        ev.append(_dlg(2, a, b, "CardHead", f"{{\\an5\\pos(960,494)\\1c{_c(PARCHMENT)}\\fad(450,450)}}"
                                           f"{_esc(c['heading'].upper())}"))
        ev.append(_dlg(2, a, b, "CardTag", f"{{\\an5\\pos(960,414)\\1c{_c(GOLD)}\\fad(450,450)}}PART {c['n']}"))
    return ev


def end_card_events(start: float, end: float) -> list[str]:
    """Follow for more, the journal line in the channel's truthful register (doctrine §12: a challenge,
    no guarantee, no fake scarcity), the link on the channel page."""
    try:
        import journal_cta
        name, line, close = journal_cta.EXPLAINED_CARD_LINES
    except Exception:  # noqa: BLE001
        name, line, close = ("THE STOIC RESET", "30 days to the man you keep promising to be",
                             "Day one starts tonight. Link on our channel page")
    a, b = start, end
    fade = "\\fad(900,700)"
    red = f"{{\\1c{_c(RED)}}}RESET{{\\1c{_c(WHITE)}}}"
    title = _esc(name).replace("RESET", red)
    return [
        _dlg(0, a, b, "CapShade", "{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c&H000000&\\1a&H50&" + fade + "}"
                                  "m 0 0 l 1920 0 1920 1080 0 1080{\\p0}"),
        _dlg(2, a, b, "CardTag", f"{{\\an5\\pos(960,300)\\1c{_c(GOLD)}{fade}}}FOLLOW FOR MORE"),
        _dlg(2, a, b, "CardHead", f"{{\\an5\\pos(960,440)\\1c{_c(WHITE)}{fade}}}{title}"),
        _dlg(2, a, b, "Cap", f"{{\\an5\\pos(960,570)\\1c{_c(PARCHMENT)}{fade}}}A 30-day guided journal. One page a day."),
        _dlg(2, a, b, "Cap", f"{{\\an5\\pos(960,680)\\1c{_c(WHITE)}{fade}}}{_esc(line)}"),
        _dlg(2, a, b, "Cap", f"{{\\an5\\pos(960,780)\\1c{_c(GOLD)}{fade}}}{_esc(close)}"),
    ]


def build_ass(chunks: list[dict], cards: list[dict], end: tuple[float, float] | None) -> str:
    import edit_type
    cap, head, tag = edit_type.QUOTE_FONT, edit_type.AUTHOR_FONT, edit_type.AUTHOR_FONT

    def style(name, font, fs, color, spacing=0):
        return (f"Style: {name},{font},{fs},{color},{color},&H00000000,&H00000000,0,0,0,0,100,100,{spacing},0,1,0,0,2,0,0,0,1")
    styles = [style("Cap", cap, CAP_FS, "&H00FFFFFF"), style("CapShade", cap, CAP_FS, "&H00000000"),
              style("CardHead", head, 92, f"&H00{_c(PARCHMENT)[2:-1]}", 6), style("CardTag", tag, 38, f"&H00{_c(GOLD)[2:-1]}", 9)]
    events = caption_events(chunks) + card_events(cards) + (end_card_events(*end) if end else [])
    return (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n" + "\n".join(styles)
            + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            + "\n".join(events) + "\n")


def part_cards(script: dict, voice: dict, bounds: list[float]) -> list[dict]:
    """A card at each part that has a chapter heading. The first one waits for the cold open's
    first line (by ~5 s); the others open right after the dip."""
    out, n = [], 0
    for i, p in enumerate(script["parts"]):
        if not p.get("chapter"):
            continue
        n += 1
        a = COLD_CARD_AT if i == 0 else bounds[i] + 0.35
        out.append({"part": i, "n": n, "heading": p["chapter"], "start": round(a, 3), "end": round(a + CARD_SECONDS, 3)})
    return out


# ------------------------------------------------------------------ the music
def music_graph(voice_in: str, music_in: str, base_volume: float, total: float, lifts: list[tuple[float, float]],
                ramp: float = 0.7) -> str:
    """The audio graph: the voice padded to the video's length, the bed lifted at the cards and
    ducked under the voice (sidechain compressor), the two mixed -> [aout]."""
    terms = "".join(f"+{MUSIC_LIFT}*clip(min((t-{a:.2f})/{ramp},({b:.2f}-t)/{ramp}),0,1)" for a, b in lifts)
    return (f"[{voice_in}:a]aresample=44100,apad=whole_dur={total:.2f},atrim=0:{total:.2f},asplit=2[vm][vs];"
            f"[{music_in}:a]aresample=44100,volume='{base_volume}{terms}':eval=frame,atrim=0:{total:.2f},"
            f"afade=t=in:d=1.5,afade=t=out:st={max(0.0, total - 3.0):.2f}:d=3[mb];"
            "[mb][vs]sidechaincompress=threshold=0.015:ratio=9:attack=20:release=600:makeup=1[md];"
            "[vm][md]amix=inputs=2:duration=first:normalize=0[aout]")
