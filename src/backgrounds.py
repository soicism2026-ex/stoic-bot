"""
Background video sourcing for the daily Short.

Source chain (first that succeeds wins):
  0. Guide library — assets/guide/*.mp4, only for the recurring-character
     bookend slots (REEL_GUIDE_SLOTS). Empty by default.
  1. Generated MOTION — Kling 3.0 via api.higgsfield.ai; the beat as moving
     footage. OFF unless REEL_KLING_BG=1 + HIGGSFIELD_API_KEY (see kling.py)
  2. Generated STILL — imagegen.py + Ken Burns. OFF unless REEL_IMAGE_BG=1
  3. Pixabay — portrait clip, works reliably from GitHub Actions (PIXABAY_API_KEY)
  4. Pexels  — secondary source; free-tier keys may 403 from cloud IPs (PEXELS_API_KEY)
  5. Synthetic — ffmpeg lavfi dark-gradient; always available, no network needed
  6. Local rotation — assets/backgrounds/ deterministic fallback

A run never breaks: every stage catches its own errors and tries the next.
"""
import os
import subprocess
import proc
import sys
from pathlib import Path

from airday import today as _air_day

import requests

# Which provider actually served the most recent clip. Recorded in posts.csv
# so background source is a MEASURABLE variable: the 2026-08 switch from stock
# video to AI stills coincided with a 3.8x drop in day-3 views and could only
# be established by inferring from commit dates, because this was never logged.
LAST_BG_SOURCE = ""


def _note_source(label: str) -> str:
    global LAST_BG_SOURCE
    LAST_BG_SOURCE = label
    return label



ROOT = Path(__file__).resolve().parent.parent
BG_DIR = ROOT / "assets" / "backgrounds"

# Curated, COMMITTED library of the recurring marble-statue GUIDE character that
# opens and closes every short. Stock search can only ever approximate the guide
# (a different bust every day); a hand-made library makes it the SAME character,
# which is the whole point of a recurring guide. Empty by default — the pipeline
# falls straight through to stock search, so this is purely additive.
# See docs/guide_clip_prompts.md for how to fill it.
GUIDE_DIR = ROOT / "assets" / "guide"

# Fixed seed for the generated guide. Same seed + same prompt = the same statue
# every day, which is the entire point of a recurring character. Change this
# only to deliberately recast the guide — it will look like a different person.
GUIDE_SEED = int(os.environ.get("REEL_GUIDE_SEED", "20260806"))

# Appended to the CLOSING bookend's prompt only. Same seed keeps the same
# statue; this changes the shot so the close reads as the guide receding rather
# than as the opening frame played twice.
GUIDE_CLOSING_SHOT = os.environ.get(
    "REEL_GUIDE_CLOSING_SHOT",
    "wider framing, the figure smaller in the frame, turned slightly away, "
    "light falling off into darkness",
)

# Scene-matching relevance window. Stock APIs return results ranked by relevance,
# so we only ever pick from the TOP few (result #1 matches the query; #40 is
# barely related). This is the difference between footage that FITS the words and
# footage that feels random. Small window = high relevance + a little variety.
BG_TOP_N = int(os.environ.get("REEL_BG_TOP", "3"))


def _relevant_index(pool_len: int) -> int:
    """Deterministic pick from only the top-BG_TOP_N most-relevant results."""
    window = max(1, min(pool_len, BG_TOP_N))
    return (_air_day().toordinal() + _bg_offset()) % window

PEXELS_SEARCH_URL = "https://api.pexels.com/videos/search"
PIXABAY_VIDEO_URL = "https://pixabay.com/api/videos/"

# Each theme maps to 3 query options that rotate by date (+ bg_offset).
# This means consecutive days with the same theme still get visually different
# results, and themes that previously all fell to "nature cinematic dark" now
# have their own distinctive visual identity.
# Hard Stoic symbolism, split by register:
#   MARBLE/RUINS (contemplative, timeless) — wisdom, virtue, mortality, time,
#     control, justice, friendship, impermanence
#   STORM/FORGE (intense, brooding) — resilience, anger, adversity, fear,
#     desire, ego, discipline, purpose
# Every query is dark, dramatic and classical so the gold text + grade reads.
THEME_QUERY_POOLS: dict[str, list[str]] = {
    # ---- marble & ruins register ----
    # Queries deliberately avoid terms that return human figures ("bust", "statue",
    # "figure", "warrior", "climber") — Pixabay's semantic search surfaces classical
    # reclining/standing figures for those terms. Keep to architecture, fire, nature.
    "mortality":    ["roman stone pillars dramatic shadow dark", "ancient roman ruins fog dark", "candle flame dark dramatic still"],
    "time":         ["weathered marble columns decay dark", "crumbling ancient ruins storm clouds", "stone archway dust mist dark"],
    "control":      ["still reflecting pool temple dark", "rain falling stone temple dark", "zen stone monolith mist"],
    "virtue":       ["roman stone columns noble dramatic light", "greek temple golden hour dark", "ancient stone inscription tablet dark"],
    "wisdom":       ["ancient library candlelight stone", "stone archway shadow contemplative dark", "old manuscripts dark desk candle"],
    "impermanence": ["crumbling stone wall erosion moss dark", "ash embers floating dark", "withered ruins overgrown fog"],
    "justice":      ["marble scales balance dramatic dark", "roman columns shafts light dark", "ancient columns storm dramatic dark"],
    "friendship":   ["roman stone archway warm light dark", "roman columns warm sunset", "ancient stone relief carving dark"],
    # ---- storm & forge register ----
    "discipline":   ["blacksmith forge sparks dark dramatic", "lightning storm dramatic rain dark", "mountain peak blizzard dark stormy"],
    "resilience":   ["lone tree lightning storm dark", "waves crashing black rocks dark", "wind storm dark dramatic cliffs"],
    "purpose":      ["mountain summit storm clouds dark", "lighthouse dark stormy sea", "blacksmith hammer anvil sparks dark"],
    "ego":          ["shattered stone dark dramatic ruins", "crumbling stone ruins shadow dark", "storm clouds dramatic dark sky"],
    "anger":        ["molten forge fire sparks dark", "volcanic lava flow night dramatic", "violent stormy sea waves dark"],
    "desire":       ["fire embers slow motion dark", "golden flame shadow black dramatic", "molten gold pour dark"],
    "fear":         ["dark stormy forest fog dramatic", "lightning night sky dramatic", "dark stone corridor fog dramatic"],
    "adversity":    ["blizzard mountain cliff dark ice storm", "blacksmith hammer anvil sparks", "rough sea storm cliff rocks dark"],
}

# Fallback pool — used only if no keyword matches. Three options so even the
# fallback rotates rather than always looking the same.
DEFAULT_QUERIES = [
    "ancient marble ruins atmospheric dark",
    "dramatic storm clouds cinematic dark",
    "classical stone columns shadow fog dark",
]

# When a render uses 3 background clips, clips 1 and 2 pull from these
# diversity pools so each clip has a distinctly different look.
DIVERSITY_QUERIES = [
    # Clip 1 — serene nature: soft, slow, meditative (low-cortisol vibe).
    # Deliberately calm (mist, dawn, soft light) rather than "crashing/storm".
    [
        "misty mountains calm dawn cinematic slow",
        "soft clouds drifting golden light serene",
        "calm sea horizon mist golden hour peaceful",
        "sunlight forest fog peaceful slow cinematic",
    ],
    # Clip 2 — classical marble statues, busts & pillars (the Stoic aesthetic
    # the channel is going for). Curated terms that return real sculpture rather
    # than the odd reclining figures generic "statue" searches surface.
    [
        "marble statue classical sculpture dramatic light dark",
        "ancient greek marble bust shadow cinematic",
        "roman marble columns pillars golden light dark",
        "classical stone sculpture dramatic chiaroscuro dark",
    ],
]


def _bg_offset() -> int:
    """Offset for the deterministic-by-date pick. Set by the QA retry loop
    (REEL_BG_OFFSET=attempt) so a failed render gets a different clip on retry.
    Read at call time, not import time, because daily_post.py changes it
    between attempts without reimporting this module."""
    try:
        return int(os.environ.get("REEL_BG_OFFSET", "0"))
    except ValueError:
        return 0

# For refresh_backgrounds.py backward-compat — flat list of all queries.
THEME_QUERIES = [(kw, qs[0]) for kw, qs in THEME_QUERY_POOLS.items()]
DEFAULT_QUERY = DEFAULT_QUERIES[0]

# Dark colour palettes (hex) for synthetic backgrounds, keyed by theme keyword.
_SYNTHETIC_COLOURS = {
    "mortality":    "0x0b0c1e",
    "discipline":   "0x0a1015",
    "time":         "0x100e08",
    "control":      "0x091212",
    "virtue":       "0x0e0c18",
    "wisdom":       "0x120f0a",
    "resilience":   "0x0a0f0a",
    "purpose":      "0x12100a",
    "impermanence": "0x0e0c0a",
    "justice":      "0x140a0a",
    "ego":          "0x10100a",
    "anger":        "0x180808",
    "desire":       "0x140c08",
    "fear":         "0x080810",
    "friendship":   "0x0a0e14",
    "adversity":    "0x0c0c0c",
}


def _search_term(theme: str, clip_idx: int = 0) -> str:
    """Return a query string for the given theme and clip index.

    clip_idx=0 uses the theme-specific query pool.
    clip_idx>0 uses a diversity pool so consecutive clips look visually distinct.
    """
    day = _air_day().toordinal() + _bg_offset()
    # Scene-matched b-roll: daily_post sets REEL_BG_FLAVOR / REEL_BG_FLAVOR1 /
    # REEL_BG_FLAVOR2 (from the content engine's broll_queries — each literally
    # depicting what the voiceover says in that third — or from the per-format
    # visual world). Any clip without a flavor falls through to the old pools.
    flavor = os.environ.get(
        f"REEL_BG_FLAVOR{clip_idx if clip_idx else ''}", "").strip()
    if flavor:
        return flavor
    if clip_idx > 0:
        slot = DIVERSITY_QUERIES[(clip_idx - 1) % len(DIVERSITY_QUERIES)]
        return slot[day % len(slot)]
    t = (theme or "").lower()
    for keyword, queries in THEME_QUERY_POOLS.items():
        if keyword in t:
            return queries[day % len(queries)]
    return DEFAULT_QUERIES[day % len(DEFAULT_QUERIES)]


def _guide_slots() -> set[int]:
    """Clip indices that should show the recurring GUIDE character.

    daily_post.py sets REEL_GUIDE_SLOTS="0,5" — the bookends of the 6-clip
    assembly. Read at call time (the QA retry loop mutates env between attempts).
    """
    raw = os.environ.get("REEL_GUIDE_SLOTS", "").strip()
    slots: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            slots.add(int(part))
    return slots


def _guide_clip(clip_idx: int) -> Path | None:
    """Pick a clip from the committed guide library, or None if there isn't one.

    Rotates deterministically by date so the guide varies day to day, and offsets
    the CLOSING bookend so the open and close of the same short are never the
    identical clip (that reads as a loop bug, not as a returning character).
    """
    if not GUIDE_DIR.is_dir():
        return None
    clips = sorted(p for p in GUIDE_DIR.glob("*.mp4") if p.stat().st_size > 1_000)
    if not clips:
        return None
    slots = sorted(_guide_slots())
    # Position of this slot among the guide slots: 0 = opener, 1 = closer, ...
    rank = slots.index(clip_idx) if clip_idx in slots else 0
    day = _air_day().toordinal() + _bg_offset()
    # Stride by a number coprime-ish with the library size so the opener/closer
    # pair drifts apart instead of always sitting next to each other.
    stride = 1 + (len(clips) // 3)
    return clips[(day + rank * stride) % len(clips)]


def _rotate_local() -> Path:
    """Original fallback: rotate deterministically by day over local clips."""
    clips = sorted(BG_DIR.glob("*.mp4"))
    if not clips:
        raise FileNotFoundError(
            f"No background clips in {BG_DIR}. Drop a few royalty-free vertical "
            f"MP4s there (Pexels Videos)."
        )
    return clips[(_air_day().toordinal() + _bg_offset()) % len(clips)]


def _pick_vertical_file(video: dict) -> str | None:
    """Pick the best vertical MP4 link from a Pexels video result.

    Prefers portrait video_files (height >= width); if none exist (some Pexels
    portrait videos only have landscape-dimensioned file variants) falls back to
    any MP4 — the search was already filtered with orientation=portrait so the
    video itself is vertical.
    """
    all_mp4 = [
        f for f in video.get("video_files", [])
        if f.get("file_type") == "video/mp4" and f.get("link")
    ]
    if not all_mp4:
        return None

    portrait = [f for f in all_mp4 if (f.get("height") or 0) >= (f.get("width") or 0)]
    pool = portrait or all_mp4  # fall back to any MP4 if no portrait variants

    # Quality-first: pick the highest-resolution variant up to 4K tall. Stock 4K
    # downscaled to 1080p is far crisper than a native-1080p file, so we deliberately
    # prefer the largest source the enhancement chain can sharpen from. Files taller
    # than ~4K are skipped (huge download, no visible gain after the 1080p crop).
    MAX_H = 3840

    def _res(f: dict) -> int:
        h = f.get("height") or 0
        return h if h <= MAX_H else -1   # over-4K ranks below everything usable

    pool.sort(key=_res, reverse=True)
    return pool[0]["link"]


def _fetch_from_pexels(theme: str, out_path: Path, query: str = "") -> Path:
    api_key = os.environ.get("PEXELS_API_KEY")
    if not api_key:
        raise RuntimeError("PEXELS_API_KEY not set")

    if not query:
        query = _search_term(theme)
    resp = requests.get(
        PEXELS_SEARCH_URL,
        headers={"Authorization": api_key},
        params={
            "query": query,
            "orientation": "portrait",
            "per_page": 80,
            "content_filter": "high",  # Pexels strict content filter
        },
        timeout=30,
    )
    resp.raise_for_status()
    videos = resp.json().get("videos", [])
    if not videos:
        raise RuntimeError(f"Pexels returned no videos for '{query}'")

    # Pick from the TOP few most-relevant results so the clip actually matches
    # the query (Pexels sorts by relevance). Retry offset varies within the
    # window, keeping it relevant AND slightly varied.
    video = videos[_relevant_index(len(videos))]
    link = _pick_vertical_file(video)
    if not link:
        raise RuntimeError("No suitable vertical MP4 in chosen Pexels result")

    with requests.get(link, stream=True, timeout=120) as dl:
        dl.raise_for_status()
        with open(out_path, "wb") as fh:
            for chunk in dl.iter_content(chunk_size=1 << 16):
                if chunk:
                    fh.write(chunk)

    if not out_path.exists() or out_path.stat().st_size < 10_000:
        raise RuntimeError("Downloaded Pexels clip is empty/too small")

    return out_path


# Tags that mark glamour / fashion / fitness-model footage. Always avoided;
# REEL_BG_AVOID_TAGS adds more per format (comma-separated).
OFF_TONE_TAGS = ("model", "fashion", "sexy", "bikini", "lingerie", "selfie",
                 "makeup", "glamour", "posing", "pose")


def _off_tone(tags: str) -> bool:
    words = {t.strip().lower() for t in (tags or "").split(",") if t.strip()}
    extra = [t.strip().lower() for t in
             os.environ.get("REEL_BG_AVOID_TAGS", "").split(",") if t.strip()]
    bad = set(OFF_TONE_TAGS) | set(extra)
    return any(w in bad or any(b in w.split() for b in bad) for w in words)


_GENERIC_WORDS = {"man", "men", "person", "people", "alone", "the", "a", "of",
                  "in", "on", "and", "close", "up", "dark", "cinematic"}


def _relevant_hits(hits: list, query: str, require_all: bool = False) -> list:
    words = [w for w in query.lower().split() if w not in _GENERIC_WORDS]
    if not words:
        return hits

    def has(h, w):
        # short stem so boxer~boxing, running~runner
        stem = w[:4] if len(w) > 5 else w[:3]
        return any(t.strip().startswith(stem) or f" {stem}" in f" {t.strip()}"
                   for t in (h.get("tags") or "").lower().split(","))

    every = [h for h in hits if all(has(h, w) for w in words)]
    if require_all:
        return every
    return every or [h for h in hits if has(h, words[0])]


def _fetch_from_pixabay(theme: str, out_path: Path, query: str = "",
                        strict: bool = False) -> Path:
    """Download a portrait video from Pixabay (requires PIXABAY_API_KEY)."""
    api_key = os.environ.get("PIXABAY_API_KEY")
    if not api_key:
        raise RuntimeError("PIXABAY_API_KEY not set")

    if not query:
        query = _search_term(theme)
    resp = requests.get(
        PIXABAY_VIDEO_URL,
        params={
            "key": api_key,
            "q": query,
            "per_page": 50,  # more candidates for the relevance filter
            "order": "popular",
            "safesearch": "true",   # block adult/inappropriate content
            "video_type": "film",   # actual footage, not animation
        },
        timeout=30,
    )
    resp.raise_for_status()
    hits = resp.json().get("hits", [])

    # TONE GUARD. "boxer training" came back as a woman posing in workout
    # clothes — a fitness-model clip, wrong for a stoic edit. Pixabay tags
    # every hit, so drop the off-tone ones before picking.
    hits = [h for h in hits if not _off_tone(h.get("tags", ""))] or hits
    # RELEVANCE, checked BEFORE the portrait preference. order=popular ranks
    # anything matching ONE word, and the portrait filter used to run first:
    # when no vertical clip matched, the "relevant" pick fell back to any
    # vertical clip — "boxer training" gave a sailing ship, "man running
    # rain" a herd of horses. In strict mode (edits) an unmatched query
    # raises so Pexels gets a turn before an off-topic clip airs.
    every = _relevant_hits(hits, query, require_all=True)
    if strict and not every:
        raise RuntimeError(f"Pixabay has nothing tagged for every word of '{query}'")
    relevant = every or _relevant_hits(hits, query) or hits
    # Prefer portrait (height >= width) among the relevant ones.
    portrait = [
        h for h in relevant
        if (h.get("videos", {}).get("large", {}).get("height", 0) >=
            h.get("videos", {}).get("large", {}).get("width", 1))
    ]
    pool = portrait or relevant
    if not pool:
        raise RuntimeError(f"Pixabay returned no videos for '{query}'")

    pick = pool[_relevant_index(len(pool))]
    url = None
    for size in ("large", "medium", "small"):
        v = pick.get("videos", {}).get(size, {})
        if v.get("url"):
            url = v["url"]
            break
    if not url:
        raise RuntimeError("No usable URL in Pixabay response")

    with requests.get(url, stream=True, timeout=120) as dl:
        dl.raise_for_status()
        with open(out_path, "wb") as fh:
            for chunk in dl.iter_content(chunk_size=1 << 16):
                if chunk:
                    fh.write(chunk)

    if not out_path.exists() or out_path.stat().st_size < 10_000:
        raise RuntimeError("Pixabay clip too small")
    return out_path


def _fetch_synthetic(theme: str, out_path: Path) -> Path:
    """Generate a dark atmospheric background via ffmpeg lavfi (no network needed).

    Produces a 2-second loopable clip. render.py's stream_loop -1 fills the full
    Short duration; Ken Burns zoom makes the still frame feel alive.
    """
    t = (theme or "").lower()
    colour = _SYNTHETIC_COLOURS.get(
        next((k for k in _SYNTHETIC_COLOURS if k in t), ""), "0x0c0c1a"
    )
    # solid dark colour → vignette darkens edges → subtle warmth via hue nudge
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"color=c={colour}:size=1080x1920:rate=1:duration=2",
        "-vf", "vignette=PI/3.5:eval=init",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    proc.run(cmd, check=True, capture_output=True)
    if not out_path.exists() or out_path.stat().st_size < 1_000:
        raise RuntimeError("Synthetic background generation failed")
    return out_path


# slot index -> pre-generated storyboard clip (set by daily_post; empty = off)
PRESET: dict = {}


def _animate_prefetch(n: int, theme: str, out_path) -> None:
    """VIDEO BACKGROUNDS test (src/animator.py): never raises."""
    try:
        import animator
        animator.reset()
        animator.prefetch(n, theme, Path(out_path).parent)
    except Exception as e:  # noqa: BLE001
        print(f"[background] animator skipped: {e}", file=sys.stderr, flush=True)


def _animate_swap(slot: int, out_path) -> None:
    try:
        import animator
        animator.animate_slot(slot, Path(out_path))
    except Exception as e:  # noqa: BLE001
        print(f"[background] animator swap skipped: {e}", file=sys.stderr, flush=True)


def fetch_background(theme: str, out_path: Path, clip_idx: int = 0) -> Path:
    """
    Return a background clip for today's Short.

    clip_idx drives visual diversity: 0=theme-specific, 1=nature, 2=architecture.
    Chain: Pixabay → Pexels → Synthetic (lavfi) → Local rotation.
    Every stage catches its own failures so a run never breaks.
    """
    out_path = Path(out_path)

    # WORDS ON BLACK (the style lab, src/style_lab.py): no picture at all, a black frame.
    if os.environ.get("REEL_BG_BLACK", "").strip() == "1":
        proc.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                  "color=c=black:size=1080x1920:rate=1:duration=2", "-c:v", "libx264",
                  "-preset", "ultrafast", "-crf", "28", "-pix_fmt", "yuv420p", str(out_path)],
                 check=True, capture_output=True)
        print(f"[background] SOURCE={_note_source('BLACK')} slot={clip_idx} file={out_path.name}", flush=True)
        return out_path

    # STORYBOARD (highest priority). daily_post pre-generates the approved
    # storyboard's shots and registers them here by slot. A slot whose shot
    # failed is simply absent, and falls through to the normal chain below.
    pre = PRESET.get(clip_idx)
    if pre is not None and Path(pre).exists():
        if Path(pre).resolve() != out_path.resolve():
            import shutil
            shutil.copyfile(pre, out_path)
        print(f"[background] SOURCE={_note_source('STORYBOARD')} "
              f"slot={clip_idx} file={out_path.name}", flush=True)
        return out_path

    # PAINTED (REEL_PICTURE=painted, src/painter.py). Every slot is a painted
    # still (FLUX.2 [klein] via imagegen.generate_still, cached), its scene
    # from the quote's `scenes` or the template from its stock keyword. The
    # first slot asks for all of them at once. A slot that cannot be painted
    # falls through to the stock chain below for its own keyword; Kling and
    # the old still path are skipped.
    painted = False
    try:
        import painter
        painted = painter.enabled()
        if painted:
            if clip_idx == 0:
                painter.SLOTS.clear()
                painter.ANIMATED.clear()
                painter.prefetch(int(os.environ.get("REEL_BG_CLIPS", "1") or 1), theme)
                _animate_prefetch(int(os.environ.get("REEL_BG_CLIPS", "1") or 1), theme, out_path)
            got = painter.fetch_slot(clip_idx, out_path, theme)
            if got is not None:
                _animate_swap(clip_idx, out_path)
                print(f"[background] SOURCE={_note_source('PAINTED')} slot={clip_idx} "
                      f"file={Path(got).name}", flush=True)
                return Path(got)
    except Exception as e:  # noqa: BLE001
        print(f"[background] painter skipped: {e}", file=sys.stderr, flush=True)

    query = _search_term(theme, clip_idx=clip_idx)
    # EDITS tag the shots meant for a free AI still with "still:" (statues,
    # the ancient world — things stock video can't show). With
    # REEL_IMAGE_TAGGED_ONLY=1, ONLY those go to the image model; every other
    # slot is real stock VIDEO, because motion is what an edit lives on.
    wants_still = query.lower().startswith("still:")
    if wants_still:
        query = query[len("still:"):].strip()
    tagged_only = os.environ.get("REEL_IMAGE_TAGGED_ONLY", "0") not in ("0", "", "false", "False")

    # GUIDE LIBRARY (highest priority, zero cost, zero network). If this clip is
    # a guide bookend AND the owner has committed a curated library, use it — a
    # consistent recurring character beats whatever bust stock returns today.
    # No library => returns None and everything below runs exactly as before.
    if clip_idx in _guide_slots():
        try:
            g = _guide_clip(clip_idx)
            if g is not None:
                print(f"[background] SOURCE={_note_source('GUIDE_LIBRARY')} file={g.name}", flush=True)
                return g
        except Exception as e:  # noqa: BLE001
            print(f"[background] guide library skipped: {e}", file=sys.stderr, flush=True)

    # GENERATED MOTION (REEL_KLING_BG=1 + HIGGSFIELD_API_KEY). The owner's
    # objection to the stock version was not relevance, it was life: "I mean
    # like actual animated videos that relate exactly to what we're talking
    # about not just a still video of water". Kling returns the beat as moving
    # footage. Ranked above imagegen because a generated STILL with a Ken Burns
    # push is the thing being replaced. Returns None when off or on any
    # failure, so the chain below is untouched.
    try:
        if painted:
            raise RuntimeError("painted picture: stock fallback only")
        import kling
        k = kling.fetch_clip(query, out_path)
        if k is not None:
            print(f"[background] SOURCE={_note_source('KLING')} "
                  f"query='{query}' file={k.name}", flush=True)
            return k
    except Exception as e:  # noqa: BLE001
        print(f"[background] kling skipped: {e}", file=sys.stderr, flush=True)

    # PIVOT: when image generation is enabled (REEL_IMAGE_BG=1 + OPENAI_API_KEY),
    # generate a cinematic still that depicts THIS query exactly, instead of
    # searching stock. Returns None (and we fall through to stock) if disabled or
    # if anything fails, so it can never break a render.
    try:
        import imagegen
        if painted:
            raise RuntimeError("painted picture: the painter already tried this slot")
        if tagged_only and not wants_still:
            raise RuntimeError("stock video slot (edit) — no still")
        # The guide bookends get a FIXED seed, so FLUX returns the same statue
        # every single day — a genuine recurring character, for free. B-roll
        # slots pass no seed so they stay varied.
        slots = sorted(_guide_slots())
        seed = GUIDE_SEED if clip_idx in slots else None
        gen_query = query
        if seed is not None and slots and clip_idx == slots[-1]:
            # SAME seed (same statue) but a different shot, so the closing
            # bookend is a RETURN to the character rather than a repeat of the
            # opening frame. Without this the seed lock is too good: identical
            # seed + identical prompt gave a byte-identical image, and the short
            # opened and closed on exactly the same picture.
            gen_query = f"{query}, {GUIDE_CLOSING_SHOT}"
        gen = imagegen.generate_clip(gen_query, out_path, seed=seed)
        if gen is not None:
            print(f"[background] SOURCE={_note_source('GENERATED')} query='{query}' file={gen.name}", flush=True)
            return gen
    except Exception as e:  # noqa: BLE001
        print(f"[background] imagegen skipped: {e}", file=sys.stderr, flush=True)

    strict = os.environ.get("REEL_BG_STRICT", "0") not in ("0", "", "false", "False")
    chain = [
        ("PIXABAY",   lambda: _fetch_from_pixabay(theme, out_path, query=query, strict=strict)),
        ("PEXELS",    lambda: _fetch_from_pexels(theme, out_path, query=query)),
    ]
    if strict:
        # Nothing matched exactly anywhere: a loosely matching clip still
        # beats the synthetic fallback.
        chain.append(("PIXABAY", lambda: _fetch_from_pixabay(theme, out_path, query=query)))
    chain.append(("SYNTHETIC", lambda: _fetch_synthetic(theme, out_path)))
    for label, fn in chain:
        try:
            path = fn()
            print(f"[background] SOURCE={_note_source(label)} query='{query}' file={path.name}", flush=True)
            return path
        except Exception as e:  # noqa: BLE001
            print(f"[background] {label} failed: {e}", file=sys.stderr, flush=True)

    local = _rotate_local()
    print(f"[background] SOURCE={_note_source('LOCAL_FALLBACK')} file={local.name}", flush=True)
    return local
