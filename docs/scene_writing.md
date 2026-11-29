# Scene writing: what each Short shows, and which words get the gold

For Varro (the weekly restocker). Every new quote in `data/edit_quotes.json` should
carry `scenes`, validated by `python scripts/shelf.py check FILE`
(`shelf.scene_problems`); it is optional for old quotes and goes after `visuals`.
The painter (image model) reads `scenes`. The gold words live in ONE place,
`data/edit_type.json` (Callimachus's type; `tests/test_edit_type.py` checks them):
add the new quote's entry there too.

## The fields

- `scenes`: 6 to 8 strings, in on-screen order, one per cut (about 1.3 s each over a
  10 s Short). Each is ONE shot an image model can paint, 8 to 45 words.
- Gold words, in `data/edit_type.json` under `emphasis.<quote id>`: `quote` = 1 to 3
  words or phrases from the quote, pipe-separated (the key idea, or both halves of its
  turn), set in gold italic; `hook` = ONE punch word or short phrase from the hook,
  gold from frame 0 ("loosely", "two problems", "starving": short beats long).

## Writing a shot

1. **Subject + what it is doing + where + a named physical light source.** The light
   is required (oil lamp, torchlight, firelight, dawn, sunset, overcast noon, window,
   doorway...). "Golden hour" and "torchlit" count. A bare "light" does not.
2. **Ancient Roman or Greek world, 1st-2nd century.** Clay, bronze, wool, stone,
   torches, scrolls. The linter bans what did not exist (lantern, book, paper, pen,
   glasses, clock, journal, screen...). A water clock is "water dripping from a bronze
   spout into a basin".
3. **Vertical frame, subject in the middle third.** One or two people at most.
4. **Cast tokens, never names.** `{marcus}`, `{seneca}`, `{epictetus}`, `{man}`
   (a recurring late-20s Roman man: the viewer's stand-in). Other people are plain
   ("a ragged old fisherman", "a friend's broad hand").
5. **Say what is there, never what is not.** No "no", "not", "without", "nothing",
   "never", "n't": the model paints the thing you negate. Name the light instead.
6. **No style words** (cinematic, 4k, painterly, grainy, black and white, bokeh...):
   the code adds the look. **No writing**: no signs, words, letters, notes, labels,
   pages. **No gore**, adults only.

## Directing the six to eight

- **Shot 1 is the stopper**: a person in a situation, colour, drama, something the
  viewer waits on. Never a statue, bust or postcard landscape (doctrine §6).
- **Follow the quote's own image, not its mood, and never illustrate the voice
  literally** (§6): image and words meet, they do not repeat. "A full cup trembling"
  beats "a moody room".
- **Vary scale**: close-up on hands or a face, medium, one wide. Roughly: stopper
  (medium), 2 close-ups, 1 wide, 1 medium, then the resolution.
- **Arc**: tension, then the turn the quote makes, then relief. The last two shots
  are resolve or release, never grimness (doctrine §5: leave him better, never
  smaller; the door is wide: the tired, the stuck, the ashamed).
- Gold words: the two or three that carry the line ("without arrogance", "let it
  go"), not the grammar. Hook gold: the part that names his situation.

## Three worked examples

**pile_of_troubles** (Seneca, anger). Quote: "Nothing need provoke one's anger if
one does not add to one's pile of troubles by getting angry." Hook: "Angry about
it? Now it's two problems." Gold (data/edit_type.json): hook `two problems`,
quote `by getting angry`.
1. A clay amphora shattered on a stone courtyard, red wine spreading, {man} staring
   down with clenched fists, hard noon sun (stopper: the first problem, in colour)
2. Close-up of {man}'s face, jaw tight and eyes hot, torchlight flickering from one side
3. A heap of broken pottery on a workshop floor, a second jar toppled onto it, dust
   rising in a shaft of afternoon sun through a doorway (the quote's own image: a pile)
4. {seneca} on a stone garden bench at golden hour, hands folded ... a calm and
   knowing look (the teacher, calm)
5. Close-up of {man} with eyes closed taking one slow breath, soft window light
6. {man} kneeling to gather the shards into a wicker basket with steady hands
7. {man} carrying the basket out through a stone archway, shoulders level, warm dawn
   (he deals with problem one, adds no second: resolve)

**death_behind_you** (Seneca, mortality). Quote: "...the major portion of death has
already passed." Hook: "Death isn't ahead of you." The picture finds the
quote's own image (time already spent, behind you) rather than a skull: {man} faces
the sea at a clifftop while his long shadow stretches far back behind him in the low
orange sun; a sundial shadow near the edge of its dial; water dripping from a bronze
spout into a basin; {seneca} looking back along a cypress path; a road winding down
the valley he has already walked; cupped hands catching a beam of sun; and the close,
{man} turning to the camera with a small smile. It scares no one: it wakes him up.

**naturally_dull** (Epictetus, discipline). Quote: "What then, since I am naturally
dull, shall I, for this reason, take no pains? I hope not." Hook: "Not naturally
gifted? Read this." For the man who feels behind (§1): a sweat-streaked close-up
turning from frustration to resolve under hard noon sun; blistered hands on a wooden
practice sword; a miss at the post in a puff of dust; {epictetus} nodding in a shaded
portico; a chisel chipping a clean line into marble (effort accumulating); the same
strike landing clean mid-swing; and at sunset {man} with a towel over his shoulders,
tired and proud, grinning. Talent decides where you start, and the pictures show where
effort ends up.

## Varro's restock checklist, additions

1. For every new quote, write `scenes` after `visuals` (keep `visuals`: older render
   paths and the stock fallback still use it), and its gold words in
   `data/edit_type.json`.
2. Read the quote's own image first; write the shots for it, then check shot 1 is a
   person in a situation and the last two shots resolve.
3. Run `python scripts/shelf.py check FILE`: it fails on counts, unknown cast tokens,
   negations, style words, writing requests, anachronisms, a missing light source and
   a statue opener; `pytest tests/test_edit_type.py` fails on gold words not found in
   the quote or hook.
5. Lamps: write "oil lamp"; the painter turns it into a small terracotta Roman lamp
   with an open flame (a bare "oil lamp" painted as a glass hurricane lantern).
7. Materials, every time (the first live week, 2026-11-12: a glass cup, glass
   lanterns three times, a cardigan): write "clay cup", "bronze jug", "torch in an
   iron bracket", never a bare "cup" or "lantern". The painter rewrites bare words
   (painter.PERIOD_WORDS), but a named material in the scene paints better.
   Week of 2026-11-26: a torch "on the wall" read as an electric light, a balcony had a metal railing, a boot had laces; write "torch in an iron bracket", "stone terrace", "leather sandals" (the painter now rewrites these too).
6. Words the model takes literally (first real renders, 2026-11-11): "the face of a
   boulder" painted a giant stone head, so describe an object by its shape and
   surface ("a jagged, moss-flecked grey boulder"). A light named next to a held
   object merges with it (a wine cup with a candle burning inside): put the light
   elsewhere in the room ("firelight from a hearth behind him").
   Hands in face close-ups (2026-11-18, 11-26, 11-27: three times): the model adds
   bunched fists holding an unnamed dark stick (reads as a phone or cigar) at the
   bottom of a face or chest close-up. Fill the frame with the face and shoulders
   ("face and shoulders filling the whole frame") and do not mention hands unless
   the shot is about them, and then name what they hold ("a clay jug").
   Groups (2026-11-29): "two travellers" painted five men with one face (the
   inspector flagged "the same person twice"). Ask for ONE named person per shot
   instead of a count of strangers.


4. Review before `add`: would a shot still make sense if the quote were swapped for
   another? Then it is atmosphere, not a shot; rewrite it.

## The emotional look (rule 8, owner 2026-11-24: "wow factor, get people emotional, it gets clicks")

Optional `scenes_emotional` (after `scenes`, same 6-8 shots, same checks plus the opener rule in
`shelf.scene_problems`). It airs only under `REEL_EMOTION=1` (the design lab's `emotional` look);
the live channel keeps `scenes`. Evidence: the niche's winners (data/scout.md) open on a human in
pain, and the first 1-3 s decide the swipe.

8. **Faces first, a feeling you can name.**
   - Shot 1 is an extreme close-up of a named person's face with ONE clear emotion (grief, rage,
     resolve, awe, fear, longing, shame) and a named dramatic light from one side plus "rim light".
     The validator requires: a close-up, a cast token, an emotion word.
   - Then eyes and hands in close-up: the places feeling reads (a fist opening, a hand letting go
     of a blade, eyes snapping open).
   - One scale shot: a tiny figure against a huge sky, sea, stadium or empty road. Scale makes
     the loneliness (and the release) bigger.
   - Arc across the shots: struggle, then the turning point (a wise figure, a breath, a hand
     opening), then release (sunrise, a real smile, striding out). Never end on grimness.
   - No empty rooms: every shot has a person or a part of one.

Every new quote needs `scenes_emotional` too, since 2026-11-26 (the emotional look is live for every Short): same beats as `scenes`, faces first, validated by `shelf.scene_problems`.
