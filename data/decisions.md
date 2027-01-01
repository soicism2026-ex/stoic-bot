# Owner Decisions Log — the channel's memory

**Purpose:** every directive the owner gives Claude (in chat) is recorded here so
it survives across sessions, context resets, and machines. Claude MUST read this
file at the start of any work on this repo, honor everything in it, and APPEND a
dated entry whenever the owner issues a new preference, veto, or decision.
Newest entry wins on conflict. Never delete history — strike through and add the
superseding entry.

Sibling files:
- `data/doctrine.md` — the CREATIVE philosophy (ICP, hook psychology, emotional
  core). Injected into every content-generation call.
- `CLAUDE.md` — technical/system documentation.
This file is for OPERATIONAL decisions and taste vetoes.

---

## Voice
- **2026-08-19 OWNER'S OWN VOICE via local cloning.** Owner: *"we have to use
  trending audios, and real people voices from real inspiring people."* The
  instinct is right — a human who believes the words beats any TTS — but the
  two literal versions both backfire:
  - **Trending audio CONFLICTS WITH MONETISATION.** Licensed tracks from the
    Shorts audio library route Shorts revenue to the rights holders, so a video
    using one cannot earn. Given the owner asked to be monetised by January,
    this trades the goal for the tactic. It also fights the voiceover, and
    YouTube exposes no API for "what's trending" — it would be manual, daily.
  - **Cloning a public figure is someone else's likeness** — not monetisable,
    risks the channel, and puts words in a real person's mouth they never said.
  **The version that gets the whole benefit: clone the OWNER'S OWN voice.**
  Free, legal, monetisable, unique, and impossible for a competitor to copy.
  `_synthesize_chatterbox_local` now passes `audio_prompt_path` (it previously
  could NOT clone at all — the free path only ever used Chatterbox's stock
  voice, which is exactly why the engine was disabled). Drop a 30-60s recording
  at `assets/voice/reference.wav`, set `CHATTERBOX_LOCAL=1`. A missing or
  truncated file falls back to edge-tts rather than cloning noise 3x/day.
- **2026-07-15** Paid ElevenLabs "Brian" (owner's library voice `Gubgw9l4dtIoQA9YZHgx`)
  voices the FIRST post of each day. Budget: Starter plan (30k chars/mo);
  `ELEVENLABS_POSTS_PER_DAY=1`; live credit guard; never overspend.
- **2026-07-15** VETO: "Andrew" (en-US-AndrewNeural) — owner listened, rejected after 1 post.
- **2026-07-16** VETO: "BrianEdge" (en-US-BrianNeural) — owner rejected (both caption_only posts).
- **Standing:** Christopher (en-US-ChristopherNeural) is the approved free voice.
  Any new voice requires the owner's ear before becoming default.

- **2026-07-29** PRIMARY VOICE → **Chatterbox** (Resemble AI, MIT) via Replicate,
  owner's choice after finding WanGP. Rationale: open source, beat ElevenLabs in
  blind listener tests (65.3% vs 24.5%), pay-per-second (~$1-3/mo) vs a
  subscription — and the ElevenLabs key was 401'ing anyway. Chain is now
  Chatterbox → ElevenLabs (legacy) → edge-tts → gTTS; any failure degrades the
  voice, never the channel. Tuned calm/deliberate: exaggeration 0.45,
  cfg_weight 0.35. Needs the `REPLICATE_API_TOKEN` secret.
- **2026-07-29** ACCEPTED TRADEOFF: Chatterbox returns no word-level timestamps
  (ElevenLabs did), so karaoke captions use duration-estimated timings. Fine at
  2-word chunk granularity; revisit if captions ever look out of sync.
- **2026-07-29** WanGP (Wan2GP) evaluated: real and excellent, but it is a LOCAL
  app needing a 6GB+ VRAM GPU. Owner's GTX 1650 Super has 4GB → local video
  generation is NOT viable, and CI runners have no GPU at all. Use the hosted
  APIs of the same open models instead. Do not re-propose local WanGP unless the
  GPU changes.

- **2026-07-30** Chatterbox BENCHMARKED on a free CPU runner: ~99s/post,
  8.5x realtime, 4 cores, no GPU — PASS. Repo is public so those minutes cost
  $0. Self-hosted engine (`_synthesize_chatterbox_local`) is built and gated
  behind repo variable `CHATTERBOX_LOCAL=1`; chain is local → Replicate →
  edge-tts → gTTS.
- **2026-07-30** MEASURED pacing (samples/chatterbox_*.mp3, 39-word script):
  single-shot at 0.45/0.35 = 222 wpm AND truncated the script (10.5s vs 15.3s).
  Sentence-chunking is a CORRECTNESS fix, not just pacing. New defaults
  exaggeration 0.35 / cfg_weight 0.25 / 0.40s sentence gap = 153 wpm, inside
  the 120-150 target for calm narration. Awaiting owner's ear before enabling.
- **2026-08-06** VERDICT: owner picked **variant B** by ear — exaggeration 0.45,
  cfg_weight 0.35, 0.25s sentence gap, **180 wpm**. His reason, which is the
  actual rule here: *"I like B since you have some time to think about the
  background video between chunks."* The pauses are the FEATURE — they give the
  viewer a beat to take in the background clip between lines. **Do NOT retune
  toward the 120-150 wpm textbook range**; that measurement was mine, this
  verdict is his ear, and his wins. Locked by `tests/test_voice_config.py`.
- **2026-08-06** `CHATTERBOX_LOCAL` is now **ON by default** (code default and
  workflow), so voice costs $0 with no repo variable to set. Chain: local
  Chatterbox → Replicate → ElevenLabs (legacy) → edge-tts → gTTS. The dep
  install is `continue-on-error` — a broken torch wheel degrades the VOICE,
  never stops the post. Opt out with repo variable `CHATTERBOX_LOCAL=0`.
  ~~ElevenLabs ($5/mo, key currently 401ing) is now dead weight — cancel it once
  a few posts have shipped on the local voice.~~ Superseded 2026-10-20, below.
- **2026-10-20 ELEVENLABS IS BACK.** Owner: *"Add ElevenLabs to my project"*,
  after pricing the Starter plan yearly (~$87). Why: paid "Brian" has the
  channel's best voice numbers, 2-8x the free voices within the same month.
  Brian only ever voiced the first slot of the day, so part of that gap may be
  the slot. Nothing changes on the channel until every gate below is passed, in order:
  1. **Billing, unverified.** costs.json lists Starter at $5/mo since 07-15,
     but the key has returned 401 since July, so either the plan lapsed or the
     key was revoked. The owner checks elevenlabs.io/app/subscription BEFORE
     buying anything. If Starter is still active, only a new key is needed.
  2. **A new key goes in the GitHub secret `ELEVENLABS_API_KEY`**, never in
     chat, code or a commit (local `.env` is gitignored). `check_secrets.py`
     tests it on every daily run; look for "ELEVENLABS_API_KEY — subscription
     tier" in the log.
  3. **With the owner's yes: one DRY_RUN edit-preview voiced by Brian**, next
     to the current Steffan voice. edit-preview.yml hard-codes
     `ELEVENLABS_POSTS_PER_DAY: '0'`, so it first needs a voice input.
  4. **The owner picks by ear** (the 08-30 rule). Only if Brian wins does
     daily-short.yml's `ELEVENLABS_POSTS_PER_DAY` go "0" -> "2" (every post;
     edits average ~135 spoken characters, ~8k of Starter's 30k a month at
     2/day), and tests/test_voice_ab.py moves from Steffan to Brian. ONE
     narrator still holds: this would change who it is, not bring back rotation.

- **2026-07-30** Hugging Face free tier evaluated as a voice backend: NOT viable.
  Free accounts get only **$0.10/month** of Inference Provider credits and ~5
  min/day of ZeroGPU (an interactive-Spaces perk, not a stable automation API);
  PRO is $9/mo. Our 3 posts/day need ~5 min/day of compute — right at the free
  ceiling, with cold starts and quota errors. The self-hosted path is strictly
  better: genuinely $0, unlimited, no key, already benchmarked. NOTE: we DO
  already use HF for free where it matters — hosting/downloading the Chatterbox
  model weights (cached in CI). Do not re-propose HF inference as a cost saver.

## Cadence (history matters — read all)
- 2026-07-15: ~~6/day~~ (monetization push) → flooded subscriber feeds.
- 2026-07-18: ~~4/day subscriber-first~~.
- 2026-07-20: ~~1/day quality-first~~ → starved views (+1427→+114/day). Lesson learned.
- **2026-07-24 CURRENT: 3/day.** 6 over-provisioned cron slots (GitHub drops
  scheduled runs); `MAX_POSTS_PER_DAY=3` caps actual posts.

## Content & creative
- **2026-08-21 F3 "THE QUESTION" IS LIVE** (owner picked it from the four).
  One hard question, plain type, near-black, **two seconds of REAL silence**,
  then the voice answers. Verified on decoded samples, not asserted from
  config: lead 0.0000 rms → answer 0.0814 → read beat 0.0000 → lesson 0.0814.
  - The hook is **NOT spoken** for this format — reading the question aloud
    while the viewer reads it destroys the pause the format exists for.
  - Every cinematic default is deliberately OFF (motion, atmosphere, captions,
    hook sound; heavy darkening) — they all work against a still, silent,
    near-black first frame, which is the entire pattern interrupt.
  - **Concurrent control, not blocked:** `question` takes every third rotation
    slot, so the existing format runs as a live control in the same days and
    time slots. Better than the blocked design in `format_test.md` — it removes
    the time confound instead of averaging it out. 5 F3 posts in ~5 days.
  - Posts are tagged `experiment=ftest:the_question`; `scripts/format_test.py`
    schedules only formats in `BUILT` so it cannot claim an unbuilt arm is next.
  **Bar: does any exceed 5,000 views (4x the all-time best of 1,255).**
- **2026-08-16 RETENTION IS THE METRIC, NOT VIEWS.** `data/retention.csv` (175
  rows) had never been used for anything. Views measure how hard the algorithm
  pushed a video ONCE; retention decides whether it pushes the next one. Three
  changes, all measured from this channel's own data:
  1. **Rotation weighted to `minimal`** — 70.9% median retention (n=27) vs
     quote 53.5% and rule 50.3%. Rotation is `[minimal, quote, minimal, rule]`
     — the mix AND the order matter: `[minimal, quote, rule, minimal]` has the
     same proportions but repeats minimal across the cycle boundary.
  2. **Hooks capped at FOUR WORDS.** Retention by hook length, n=100,
     r=-0.29: 1-3w **68.8%**, 4-5w 57.3%, 6-7w 54.5%, 8+w 50.0%. The old median
     was 5 words. Best hooks ever: "Not tomorrow." (255%), "It's already
     given." (202%), "Let it be." (166%).
  3. **Winning hooks fed BACK into the prompt.** It carried SEVEN avoid-blocks
     and not one example of something that worked — the model was told what not
     to do and never what to aim at. Top 6 by retention (min 60 views, capped
     at 300% so one freak loop cannot dominate) are injected each generation as
     "match their energy and length, do not reuse their words".
  **Rule: rank content decisions by retention, not views. When the two
  disagree, retention wins.**
- **2026-08-13 CUT + VARIETY (paired — never do one without the other).**
  Owner: *"more variety, shorts out."* Two instructions that pull against each
  other, resolved together.
  **CUT.** Formats → `[quote, rule, minimal]`. Age-corrected medians at 1 day:
  quote 253 (n=23), rule 253 (n=16), minimal 209 (n=30), letter 188 (n=10),
  story 132 (n=24) — and in the last week letter/story WERE the floor (four of
  the six worst posts were letters at 17v/20v/27v). Themes → 8, dropping
  friendship (155) and desire (170), the two weakest; anger/fear/resilience
  lead so LRU reaches them first.
  **VARIETY.** Three formats over 3 posts/day means each returns DAILY, which
  raises the exact repetition risk that most likely caused the 77% collapse.
  So the cut ships with a hard OPENER VARIETY rule in the system prompt plus a
  dynamically computed ban list: any word opening ≥2 of the last 15 hooks is
  named and forbidden. On live data that currently bans "rule", "the",
  "nothing".
  **Rule: do not narrow the pool further without strengthening variety inside
  it. Themes were deliberately kept at 8, not 3, for the same reason.**
- **2026-08-13 HELPFULNESS OUTRANKS EVERYTHING.** Owner: *"I want the content
  to be more helpful to people, choose stories that if you watched them you'd
  feel better about yourself and make as much people get help as possible."*
  Written into `data/doctrine.md` §5 (injected into every content call) and
  into `content.py`'s system prompt as a HELPFULNESS TEST placed ABOVE the
  emotional-core block. The test: *if a man watched this at 2am on a bad night,
  would he feel better about himself, or smaller?* If smaller, rewrite.
  Concretely: pick stories where the person GOT THROUGH IT (not just endured
  or died nobly); give one usable thing tonight; absolve before instructing;
  write for the ordinary struggle, not the 5am-PR guy — that widens reach AND
  helps more people, which point the same way here.
  **Hard ban:** shame as motivation, "nobody is coming to save you", contempt
  for people struggling, treating needing help as weakness. And if a script
  drifts toward real despair the turn MUST move the viewer toward people —
  never "endure it alone, that's what a strong man does". Isolation dressed as
  strength is the most harmful thing this niche does; this channel does not.
- **2026-08-13 CAPTIONS BACK, BUT STORY-ONLY.** Owner: *"we need the text to
  speech back"* — meaning the spoken words shown on screen, not the voice
  (which was running fine; posts logged Christopher/Steffan). Removing captions
  entirely on 2026-08-07 OVER-CORRECTED: the collision was with the QUOTE, not
  with captions as such. Under the three-act format they no longer conflict —
  during act 1 the quote is not on screen, so captions have the frame to
  themselves, and they stop the instant the quote fades in. `_build_ass` drops
  any chunk starting at/after `QUOTE_APPEAR`. **Rule: never two competing texts
  on screen at once — but read-along during the story is wanted.**
- **2026-07-06** Meditative/calm vibe baseline; NO flashing callout text (CALLOUTS off).
- **2026-07-07** Real-time karaoke captions ON — owner wants narration readable as spoken.
  Captions skip the hook's words (hook card shows them; overlap = perceived timing bug).
- **2026-07-15** Story hooks: NEVER explicit harm phrasing ("ordered to die",
  "lamed by his master") — YouTube suppressed one to 9 views. Imply stakes.
- **2026-07-19** Rule numbers are CODE-assigned (models repeat 7/9). Never let the
  model choose N.
- **2026-08-06** That code-assignment was silently DEAD for months and shipped
  "Rule 7" thirteen times (after "Rule 9" four times). Cause was not the rule
  logic: `data/posts.csv` still carried the original **7-column header** over
  12-column rows, because `logbook.py` only wrote a header when creating the
  file and `FIELDS` had since grown 7→9→10→11→12. `csv.DictReader` keys off the
  header, so `hook`, `voice_name`, `music_track`, `experiment` and `format`
  were unreadable — hook dedup, rule numbering, voice LRU/weighting and music
  LRU/weighting all went blind at once, with no error. Header repaired in place
  (no rows touched) and `logbook._repair_header()` now verifies it on every
  append, so growing FIELDS can never do this again.
  **Rule: posts.csv is read by header, so adding a column means fixing the
  header — there is a test (`test_live_posts_csv_header_matches_fields`) that
  now fails if it ever drifts again.**
- **2026-08-06** Owner: *"rule 7 is repeated consistently... and all the shorts
  are similar in content every time, don't make it happen again."* Correct, and
  the header bug was only ONE of three causes:
  1. Rule numbers — the header bug. Fixed; next rule post is Rule 12.
  2. **Music was byte-identical on 30/30 recent posts.** Cinematic mode (on by
     default) hardcoded `cinematic_score`, so `pick_music()` and the whole
     3-track pool were dead code. Now FIVE cinematic beds (E/D/F/C/G roots,
     different beat rates and reverbs), LRU-rotated blocking the last TWO —
     blocking one still let a bed return the same afternoon at 3 posts/day.
  3. **Hook dedup only looked at the last 40 rows** (~13 days at 3/day), but
     repeats came back at 17-day gaps: "Nero handed him a death sentence"
     shipped VERBATIM three times. Now every hook ever published is banned
     verbatim, with the recent window kept separately for pattern-avoidance.
  **Safeguard: `scripts/variety_check.py` runs after every post** (warn-only,
  continue-on-error) and judges the OUTPUT, not the code — verbatim hook
  repeats, duplicate rule numbers, duplicate quotes, any single
  format/theme/author/music/voice over 60% of the window, and formulaic hook
  openers. Every repetition bug so far was invisible to unit tests because the
  code was right and the DATA was wrong; this checks the data.
- **2026-07-20** Emotional core on every format + "letter" format added — owner
  wants personal, emotional, "feel seen" content.
- **2026-07-20** VETO: pov + challenge formats (caption_only style) — cut for
  weak numbers + identity whiplash. Code kept dormant for future tests.
- **Current rotation:** [rule, letter, quote, minimal, story] — one per post, LRU.

## Production quality
- **2026-08-07 FORMAT — THREE ACTS.** Owner: *"can we wait until the story is
  said before showing the quote on screen? and then after the quote is shown
  can we have a voice over of it as a lesson of the video? ... I have a hard
  time reading the quote while also listening to the dialogue."*
  1. **Story** — hook + setup narrated, quote NOT on screen.
  2. **Read beat** — quote fades in, narration STOPS (`REEL_READ_BEAT`, 2.4s).
  3. **Lesson** — narration returns, SPEAKS THE QUOTE ALOUD, then the takeaway.
  Reading and listening compete for the same attention, so the quote card was
  always losing. `content.py` emits `voiceover_story` + `voiceover_lesson`;
  `tts.synthesize_two_part()` inserts real silence and returns the boundary;
  `daily_post` passes it as `REEL_QUOTE_APPEAR` so the card fades in exactly
  when the voice stops. **Rule: never narrate over the quote's reading beat.**
  Degrades to a single take + old timing if either half is missing.
- **2026-07-22** "Nolan-level" direction: cinematic mode ON by default —
  teal-orange grade, warm halation, deep vignette, Zimmer-register generated
  score, "BRAAAM" (cinematic) hook sound on classic posts.
- **2026-07-23** Recurring GUIDE character: marble statue opens AND closes every
  short (clip 0 + clip 5 of 6); 4 scene-matched b-roll clips between, cutting
  with the narration (~every 3s). Guide is also the thumbnail.
- **2026-07-30** Higgsfield AI evaluated (cinematic video gen; unifies Kling,
  Veo, Sora, Hailuo, Soul/Cinema Studio with camera-motion presets — well suited
  to this channel's look). NOT viable as a per-post backend: free tier is 10
  credits/day AND **watermarks output** (fatal for a monetization-seeking
  channel), and the API is gated behind paid tiers with reportedly sparse docs.
  Our volume needs ~3,240 credits/month (18 clips/day at ~6 credits) — far past
  any sane plan. VIABLE ALTERNATIVE if the owner wants it: one month of a cheap
  plan to hand-generate a REUSABLE library of ~20-30 statue GUIDE clips
  (~120-180 credits, no watermark), commit them, and rotate — the guide opens
  and closes every video, so one purchase upgrades all output permanently.
  Verify current pricing before acting; Higgsfield has restructured repeatedly.
- **2026-07-31** GUIDE LIBRARY built so that path is one command away, whatever
  tool the clips come from (Higgsfield, Kling, Runway, stock, a museum phone
  video). `assets/guide/*.mp4` is COMMITTED (deliberate exception to the
  "never commit video" invariant — CI needs them on a fresh checkout) and
  `backgrounds.fetch_background()` serves it for the bookend slots only
  (`REEL_GUIDE_SLOTS`, set by daily_post), rotating by date with the closer
  offset so a short never opens and closes on the same clip. Empty folder =
  old stock behaviour exactly; a lookup failure degrades to stock, never
  breaks a render. Prompts: `docs/guide_clip_prompts.md` (30 shots, character
  bible, negative prompt, accept/reject checklist). Normaliser:
  `scripts/prep_guide_clips.py` (1080x1920, trim, mute, compress, warns past
  80 MB — committed bytes are paid for on every CI checkout, 3x/day).
- **2026-08-07** GENERATED BACKGROUNDS ARE LIVE and free: Cloudflare Workers AI
  (FLUX.1 schnell) inside the free 10k-neuron/day allowance — ~230 images/day
  free, we need 18. Chain: Cloudflare → OpenAI (only if key) → stock →
  synthetic. The recurring GUIDE is now a fixed seed (`REEL_GUIDE_SEED`), so
  it is literally the same statue daily; the CLOSING bookend keeps the seed but
  appends a different shot, because identical seed + identical prompt returned
  a byte-identical image and the short opened and closed on the same frame.
- **2026-08-07 PROMPTING RULE — NEVER NEGATE COLOUR.** FLUX kept returning a
  saturated red/cyan gel-lit statue. Writing "NOT red, NOT magenta, NOT purple"
  made it WORSE: diffusion text encoders have no reliable "not", so those
  tokens simply get rendered. Fixed by naming a PHYSICAL LIGHT SOURCE ("lit by
  a single warm candle flame just out of frame, low golden lantern light") —
  a named source carries its own colour temperature and leaves nothing to
  invent. Also removed "dramatic chiaroscuro" from the guide queries: beside a
  stoic marble bust it sits on top of the red/cyan look that saturates this
  aesthetic online. A test rejects any colour negation in the style block.
- **2026-08-07** Generated stills arrive dark and pre-graded, so render.py's
  grade (tuned for bright flat stock) double-darkened them — the visual QA said
  "too dark and murky" unprompted. `REEL_GEN_BRIGHT_LIFT` lifts brightness and
  eases contrast ONLY when backgrounds are generated.
- **2026-07-28** Backgrounds must be RELEVANT: stock picks only from top-3
  most-relevant results (`REEL_BG_TOP=3`). PIVOT ready: `src/imagegen.py`
  generates AI stills from the narration text when `OPENAI_API_KEY` secret +
  `REEL_IMAGE_BG=1` (wired in workflow; owner hasn't added the key yet —
  cost ~$0.04-0.08/image, owner decides).

## Community
- **2026-07-20** Comment replies ONLY to viewers who genuinely connect with the
  message (receptivity screen, fails closed). Never engage trolls/mockery —
  don't amplify detractors.
- Pinned comments end with a varied streak-follow subscribe line.
- Mission counter on every video: "DAY N · UNTIL DISCIPLINE IS COOL AGAIN"
  (override via `MISSION_PHRASE`).

## Quota (YouTube Data API — 10,000 units/day, hard ceiling)
- **2026-07-29** Quota exhaustion caused a `403 quotaExceeded` that *looked* like
  "YouTube credentials failed". Credentials were fine. Costs: upload 1600,
  comment/reply/unlist 50 each, list calls 1.
- Root cause: prune judged from analytics.csv view counts and never checked
  current privacy status, so it re-unlisted the SAME 72 videos on all 6 cron
  slots = 21,600 units/day by itself. Fixed: `_public_only()` status check
  (1 unit/50 ids) + `PRUNE_MAX_PER_RUN=10` cap.
- Replies were capped per RUN (5) not per DAY → 30/day = 1500 units. Now
  `MAX_REPLIES_PER_DAY=5` enforced from replied_comments.csv.
- **2026-08-06** A single Google **HTTP 500** made `check_secrets.py` print
  "YOUTUBE credentials — FAIL" and exit 1, which SKIPPED the entire pipeline
  (the 05:37 slot posted nothing). Same mistake as the quota bug: a transient
  provider error reported as a bad credential. Policy now: the pre-flight gate
  exits non-zero ONLY for a definitively bad credential (missing, 400/401,
  invalid_grant, non-quota 403). 5xx / 429 / DNS / timeout are retried with
  backoff then WARNED about. **Rule: the gate must never be the thing that
  kills the pipeline.**
- **Rule:** any new YouTube API call must be costed against the 10,000/day
  budget, remembering the workflow fires 6 cron slots per day. Uploads
  (4800/day at 3 posts) always get first claim on the budget.

## Pruning
- **2026-08-13 DISABLED.** Gated behind repo variable `PRUNE_ENABLED=1`, off.
  The goal is YPP: 3,000,000 **valid public** Shorts views in 90 days, and
  unlisting a video removes its views from that total permanently. 113 of 196
  videos sit under the 300-view bar. The channel's own numbers show the cost:
  per-video peak views sum to **69,176** while the channel total reads
  **55,290** — roughly 14k views, a fifth of everything ever earned, deleted
  from the exact metric being chased. The theory (hiding weak videos improves
  the channel quality signal) has no evidence behind it here — pruning ran
  throughout the period in which 1-day views fell 77%. Re-enable only after YPP
  is reached, if ever.
- **2026-07-28 CURRENT:** floor 300 views, only videos >7 days old, ADAPTIVE:
  threshold = max(300, 0.5 × recent median) — bar rises as the channel improves.
  (Supersedes: prune disabled during monetization push; 60v/14d interim.)

## Goals & reporting
- **2026-08-19 THE DIAGNOSIS CHANGED. 210 videos, best ever 1,255 views, ZERO
  above 5,000.** This channel has never had a breakout — it is not a suppressed
  channel, it is a channel with a hard ceiling it has never crossed in 210
  attempts. The 77% "collapse" chased for three weeks was real but was
  variation between bad and worse; the pre-collapse baseline (242 median @1d,
  1.09 subs/video) was never good either. **The repetition fixes were genuine
  bugs worth fixing and were never going to cause a breakout.**
  Root read: the format — marble statue + AI voice + gold quote card — is the
  most saturated aesthetic on Shorts. It is excellent execution of a commodity,
  and the first frame reads as "inspirational content" inside 200ms, which is
  when the thumb decides. **More polish cannot fix this.**
  → `data/format_test.md`: 20 videos, 4 genuinely different formats, ONE
  question — does any exceed 5,000 views (4x the all-time best). Interleaved
  never blocked; everything else FROZEN for the duration. A null result across
  all four means positioning/niche is wrong, not execution — which is the
  outcome three weeks of polish could never have surfaced.
- **2026-08-19 ROADMAP + TRIPWIRES.** `data/roadmap.md` holds monthly targets
  Sept 2026 → Jan 2027; `scripts/goal_check.py` prints actual-vs-target and
  fires the tripwires. **The finding that shapes the plan: YPP's two
  requirements are wildly asymmetric.** 500 subs is 159 days away at the
  current +1.71/day — reachable. 3,000,000 views/90d is **99x short**: it needs
  33,333 views/day (currently 337), or 11,111 per video per day. Even a full
  recovery to the pre-collapse baseline is still ~25x short.
  **So YPP is NOT a 5-month goal, and no plan should pretend otherwise.** The
  Gumroad product is the realistic revenue path in this window because it has
  no threshold. Views remain the top of that funnel — the input, not the finish
  line. **Primary monthly metric is views/day, not subs** (subs lag views;
  optimising subs directly chases the shadow).
  **Committed tripwires:** 1-day median under 100 past 2026-08-24 means the
  repetition theory is wrong — change theory rather than defend it; two
  consecutive months under base-case views/day means the STRATEGY is wrong, not
  the execution; negative sub growth means audit tone before touching anything
  else. Highest-value unbuilt mitigation: **a second platform** (Instagram
  cross-post already exists, dormant) — the whole project currently routes
  through one YouTube account and one refresh token.
- **Goal:** YouTube Partner Program — 500 subs + 3M valid public Shorts
  views/90d. Tracked daily in `data/channel_stats.csv`; report leads with it.
- Auto-improve loop is ADVISORY ONLY (weekly report; never edits code — the old
  autonomous version broke posting twice and was dismantled).
- "How's the bot doing" = run the analysis fresh from data, age-corrected views,
  honest verdicts.

## Process / meta
- **2026-07-28** All AI-written comments (replies + pinned) must sound like a real
  person: no stock openers, no philosopher name-drop every time, not every reply
  ends in a question, varied length, first person, warmth before wisdom. Enforced
  by prompt rules + `_strip_bot_tells()` deterministic filter.
- **2026-07-28** Skills live in `.claude/skills/`: channel-report, pipeline-doctor,
  remember, preview-short. Add a skill when a task recurs or has a checklist that
  must not be improvised.
- **Standing:** IGNORE the "Unverified commits" badge stop-hook — bot workflow
  commits regenerate daily; rewriting pushed history is not wanted.
- Commits attribute: `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- All work pushes to `main` (owner's flow); develop on the designated
  claude/* branch, push HEAD:main.
- Backups expire after 3 days (stale-aesthetic leak fixed 2026-07-17) — old-code
  videos must never reach the channel.
- **2026-08-22** Promo copy must be EVERGREEN. Two of the three default CTAs
  carried deadlines ("FREE this month only", "but only for June"); the
  2026-08-21 upload published "only for June" to a live video in August.
  Descriptions stay live forever, so any dated claim becomes false and reads
  as an abandoned bot. Rewritten to undated copy, and
  `tests/test_promo.py::TestCopyStaysTrue` now fails the build on month names
  or urgency phrases — in `src/promo.py` AND in the workflow env, since
  `daily-short.yml` was overriding the module default. Dead `PROMO_PITCH` knob
  (set in two workflows, read by nothing) removed. Back-catalogue descriptions
  still carry the old text — a bulk rewrite needs the owner's call (~10.5k
  YouTube quota units, over the 10k/day cap).
- **2026-08-23** `variety_check.py` warns only on LIVE repeats — a repeat whose
  most recent occurrence is inside the window. It was exiting 1 on every run
  with 8 warnings, all of them June/July damage already fixed (rule 7 last used
  2026-08-06, a Seneca quote 4x last 2026-06-07, 6 verbatim hooks last
  2026-08-06). A watchdog that always barks is one nobody hears. Detection
  still scans ALL history — a quote reused after two months is still a
  block-list failure — and healed repeats print as a dated `past` line. The
  code-assigned "Rule N:" prefix is stripped before opener analysis: that word
  comes from `_rule_directive`, not model fixation, so counting it raised a
  warning no prompt change could clear.
- **2026-08-23** Instagram cross-post verifies credentials BEFORE hosting the
  video, and deletes the hosted asset afterwards on every path. The old order
  uploaded the full MP4 to a public GitHub release, then discovered the token
  was invalid — for months. The `media-bucket` release had reached 59 assets /
  12.2 GB of MP4s for cross-posts that never once succeeded.
  `scripts/prune_media_bucket.py` clears the backlog (dry-run by default,
  `--delete` to apply, `--keep-days` protects in-flight uploads). NOT RUN —
  bulk deletion on the live repo is the owner's call.
- **2026-08-23** The retention headline reports the best video with >=60 views
  at a plausible (<=300%) retention, and says how many rows it excluded. It
  used to print the raw max — "Best retention: qzLbKJVZfbw at 2128.7%", a
  108-view video someone left looping — which reads as a broken pipeline and
  says nothing about the channel. `REPORT_MIN_VIEWS` is test-coupled to
  `content._winning_hooks(min_views)` so the log and the model cannot drift
  apart. Verified separately: the content engine was NOT learning from the
  outlier (it has no hook recorded, so the feedback list never saw it).
- **2026-08-23** Verified, not assumed: visual QA is log-only
  (`VQA_BLOCK_ON_FAIL=0`), so it cannot silently reject an F3 post and swap in
  a backup. F3 scores pacing 5.5 against a 5.0 pass bar — deliberately slow,
  and still passing. Prune stays gated off (`vars.PRUNE_ENABLED` unset):
  unlisting removes views from the 3M YPP count.
- **2026-08-24** The comment reply bot scans recent videos (7d) on every run
  PLUS a rotating 40-video slice of the back catalogue, sweeping everything
  about every 2 days. It previously only saw videos posted in the last 7 days
  — 21 of 229, 9% of the channel — so a viewer commenting on a three-week-old
  Short was invisible forever. The blind spot grew with the catalogue and the
  reply rate collapsed with it: 24 replies in June, 5 in July, 1 in August,
  while ~73 viewer comments sat unanswered. Measured: 171 of 229 videos sit at
  exactly 2 comments (the bot's own pinned + promo, zero viewers), so the
  channel's 495 "comments" are ~85% self-generated. Quota-safe: 1 unit per
  video, 64/run, 192/day against a 10,000 budget where each upload costs 1,600.
  Rotation uses posts.csv's row count as the run counter — it advances once
  per post and cannot drift, because it IS the log the pipeline already writes.

## Strategy pivot — 2026-08-25 — LONG-FORM FOR THE WATCH-HOUR DOOR

**The Shorts-views path to monetisation is not reachable and the numbers are
not close.** Measured 2026-08-25 from data/channel_stats.csv:

| metric | actual | YPP (500-sub tier) | gap |
|---|---|---|---|
| views/day | 314 (last 7d) | 33,333 (3M/90d) | **106x** |
| subs | 229, +0.43/day | 500 | 632 days |

Reach is also FALLING, measured at identical video age (day 3, from the
analytics time series, so this is not an age artifact):

    June median 523 views by day 3 | July 223 | August 70   (7.5x collapse)

The same 500-sub tier has a second door: **3,000 public watch HOURS in 12
months** instead of 3M Shorts views. Shorts watch time does not count toward
it; long-form does. Required traffic:

    10-min @ 35% retention -> 141 views/day
    20-min @ 35% retention ->  70 views/day

The channel already does 314 views/day. It is generating more than enough
traffic for the achievable door, in a format that cannot count toward it.

**Decision:** add long-form (10-20 min) alongside the Shorts, aimed at the
watch-hour threshold. Shorts continue unchanged as top-of-funnel discovery
and the F3 format test runs untouched — long-form is additive and does not
confound it. Long-form also converts subscribers far better than Shorts
(this channel: 1.09 subs/video), which attacks the 271-subscriber gap too.

Source material is public-domain Stoic text (Meditations, Letters from a
Stoic, Discourses) — unlimited, free, and never fabricated, same as the
quote rule for Shorts.

## 2026-08-25 — THE REGRESSION: AI stills replaced real video

Owner pushed back on the long-form pivot: *"stop avoiding the problem... a
leader charges through."* Correct. A 7.5x collapse in reach is a BUG, and
changing category instead of finding it was avoidance. Found it.

Day-3 views, compared at identical video age (analytics time series, so this
is not an age artifact):

    stock VIDEO backgrounds, 10 Jul - 6 Aug : n=82  median 217
    AI STILL backgrounds,    7 Aug onward   : n=44  median  58
    3.8x lower.  Mann-Whitney z = 5.1 — not chance.

`REEL_IMAGE_BG=1` shipped 2026-08-06/07 (commit 0b73767, Cloudflare FLUX.1).
Every background became an AI still with a slow zoom; before it, every
background was real stock VIDEO. Motion is what Shorts reward, and a still
that zooms is not motion.

**Honest limit:** day-level data is noisier — 5-6 Aug were already weak, and
voice changes landed 08-08, three-act 08-10. So this is association at the
largest identifiable change, not a proven single cause. Reverting costs one
line, so it is reverted; `REEL_IMAGE_BG="0"`. Re-enable only on a measured
win, guarded by test.

Two false leads killed by the same-period test, worth recording so they are
not re-chased:
  * MUSIC beds looked damning (cinematic_score 67% win rate vs the five new
    beds at 0-33%) — but after 2026-08-08 the ORIGINAL bed scores worst of
    all (median 38). It was a date confound, not the beds.
  * VOICE: Brian (paid) has the best numbers, but only ever voices the first
    slot of the day.

**Voice A/B verdict (owner asked to check back):** Christopher leads Steffan
on every measure over the same days and slots — median 70 vs 44, mean 175 vs
89 — but z = -1.52, short of significance. Leaning Christopher. NOT called
yet; keep both running.

**bg_source is now logged in posts.csv** (13th column). The single most
important production variable was invisible in the data and had to be
inferred from commit dates. Never again.

## 2026-08-25 — THE STORY ERA

Owner: *"these stories dont make me feel anything I want these to be
emotionally enticing to the viewer not just fun facts... real stories and real
substance"* then *"I like these push them and try them out remove the less
popular voice."*

**15 hand-written true-story scripts ship from `data/stories.json`, ordered by
(emotional power x leaves-him-better).** Nothing spoken is model-generated —
`daily_post` does not call Claude at all on a story post. A model asked for a
moving Stoic story invents a fluent, plausible, false one, and the channel's
rule is that quotes are genuine public-domain text.

**The craft rule that made the difference** (my first attempt at these failed):
do NOT write heroism. "Great man overcomes great suffering" makes a man on a
bad night feel SMALLER, which doctrine section 5 forbids. He is not failing to
survive a POW camp, he is failing to answer a text. The stories that land are
the ones where the great man was PATHETIC FIRST. **The mechanism is
RECOGNITION, not ADMIRATION.** Admiration makes him feel small; recognition
makes him feel found.

**Permanently banned from the bank**, researched and killed on section-5
grounds — do not re-propose:
  * Cato's suicide at Utica (power 10, section-5 **2**) — death framed as
    dignity is the most dangerous story in Stoicism for a man alone at 11:40pm
  * Seneca's forced suicide — same failure
  * Stockdale's torture years — every draft read as *look what he survived,
    and you can't answer a text*
  * Musonius on exile — "your problems are small", dressed as perspective
A test asserts every story scores >= 7 on leaves-him-better, whatever its power.

**Voice A/B CALLED — Steffan removed, Christopher is the only narrator.**
Christopher led on every measure over the same days and slots (median day-3
views 70 vs 44, mean 175 vs 89), though z = -1.52 is short of significance, so
this is a judgement call on a consistent lead. The deciding argument is one the
A/B could not measure: the channel has used EIGHT narrators across 222 posts,
and the one thing surviving faceless channels share is a single unmistakable
voice. Rotating narrators was destroying the asset it was measuring. **One
voice, forever** — a test stops a second drifting back in.

**Cadence cut 3/day -> 1/day.** Owner: *"we need to bring quality back."* Three
near-identical uploads a day was also the worst possible exposure to YouTube's
inauthentic-content test, which asks whether videos "feel interchangeable when
a viewer watches several in a row from the same channel."

Two quotes independently verified before shipping: the Serenus lines
(De Tranquillitate Animi I, Stewart) and the Antoninus Pius line (Historia
Augusta 10.5, Magie). The Historia Augusta is late and sometimes unreliable —
that story must always be captioned "recorded in the Historia Augusta", never
"Marcus wrote". Caveats live in the story records themselves.
- **2026-08-25** F3 "the question" FORMAT TEST COMPLETE — and it FAILED on its
  pre-registered terms. 5 posts: [51, 29, 24, 20, 16], median 24, against
  same-day controls with median 44.5 and a best of 221. It lost to the format
  it was testing against. `format_test.md` committed in advance to what a null
  result means: *"no breakouts across four genuinely different formats. The
  FORMAT was never the problem — positioning or niche is."* That verdict stands
  and it is what the story pivot acts on. Do not build F1/F2/F4 as further
  coats of paint on the same positioning.
- **2026-08-25** Story presentation is its own style pack, because the pipeline
  defaults were built for 4-word aphorisms and every one of them fights a
  confessional script: ALL CAPS off (shouting is grindset vocabulary), hook
  wrap 12 -> 30 (a 20-word hook at the old default rendered as ELEVEN lines
  filling 63% of the frame), hook sound off (a BRAAAM under "I'm not ill, and
  I'm not well" is a promise the script does not make), and NO STATUE BOOKENDS
  — a story about a man lying awake at 2am opens on a bedroom, not on Rome.
  `REEL_HOOK_CAPS` and `REEL_HOOK_WRAP` are now settings; a test fails if they
  are hardcoded back.
- **2026-08-25** Story bank volume two: **30 scripts, 30 days at 1/day.** Same
  craft rule — pathetic first, recognition not admiration. Three quotes spot-
  verified by me before merging (Marcus 6.30 "dyed with this dye"; Seneca L13
  "decide in your own favour"; Cleanthes "the ass" D.L. VII.168). One
  correction made: the narration paraphrased Gummere as "weigh your hopes as
  carefully as your fears" — his actual wording is "weigh carefully your hopes
  as well as your fears", and that line is presented as Seneca's rule, so it
  was fixed rather than left as a near-quote.
- **2026-08-25** Scheduling conflicts are ENFORCED in `stories.APART`, not left
  in prose: three sea stories close together reads as a gimmick; two Seneca
  blushing stories collide; `relaxed_by_amusement` shares a work with the
  opener; `sponge_and_egg` shares Meditations Book 5 with `the_note`. A test
  proves all 30 are still reachable — a spacing rule that starves a story is
  the failure mode.
- **2026-08-25** The banned-material scan reads PUBLISHED fields only. It first
  flagged `relaxed_by_amusement`, whose caveat says *"Seneca's next example is
  Cato relaxing with wine: CUT IT"* — an instruction to exclude. Scanning
  caveats would force production notes to be vague about exactly the material
  they exist to keep out.
- **2026-08-25 — HARD BAN: no suicide or self-harm stories, ever.** Owner:
  *"dont use any stories about suicide they are restricted on youtube you
  should know that."* Correct — the topic is advertiser-restricted regardless
  of framing, so it is a monetisation risk on top of the §5 objection. I had
  flagged Seneca Letter 78 for a decision; that was wrong to surface at all.
  Enforced in `validate_stories.BANNED`, which blocks the post. Never
  re-propose, including "carefully handled" versions.
- **2026-08-30 — VOICE: Steffan, on the owner's ear.** *(Superseded 2026-10-21: Brian, below.)* He sent
  `youtube.com/shorts/kIjqfJvj3Ps` — *"the voice on this short was better use
  this one"*. That post is Steffan. Two days earlier he had said "remove the
  less popular voice", which by views was Steffan (median day-3 70 vs 44). But
  z = -1.52 never reached significance, the sample straddles a period when
  reach was collapsing for unidentified reasons, and view count is a poor proxy
  for whether a voice sounds like a person. **On a creative call with a weak
  statistic, the ear wins.** ONE narrator still holds — this swaps which one,
  it does not reopen the rotation.
- **2026-08-30 — FEEDBACK: read the retention CURVE, not the average.** Written
  feedback is structurally unavailable: 171 of 229 videos sit at exactly 2
  comments (both the bot's own), ~73 genuine viewer comments exist channel-wide,
  and at ~112 views/day that will not change. But every viewer who scrolls away
  says exactly WHERE they left. `avg_view_pct` is an average and hides it — 55%
  could be everyone watching just over half, or half the audience leaving in the
  first second, and the fixes for those are opposite.
  `scripts/retention_curve.py` pulls `audienceWatchRatio` against
  `elapsedVideoTimeRatio` per video and reports the drop in words: *"52% gone by
  the hook · biggest drop at 45% (the turn into the lesson)"*. Runs daily,
  committed to `data/retention_curves.csv` so it accumulates.
- **2026-08-30 — PROMO_COMMENT off.** Under a 20-view video with zero viewer
  comments, a bot-posted Gumroad CTA is the exact tell that says "this is an
  automated account, nobody is here". The comment section is the only place a
  faceless channel gets to be a person; it costs more in personhood than a free
  journal earns. The description CTA stays.
- **2026-09-01 — PREFLIGHT GATE. The answer to "how do I teach you to check".**
  Owner asked how to make me catch mistakes and actually watch the videos. The
  honest answer is that teaching does not work: I *knew* to look and didn't, for
  six weeks, while deciding everything from CSVs. When a published video was
  finally opened it showed a melted AI bust with garbled pseudo-text at 12.8%
  luminance — invisible to every metric, obvious in ten seconds of looking.
  So it is a GATE, not a rule. `scripts/preflight.py` measures every render
  (mean luminance floor 18%, dead-frame tonal range, opening text coverage),
  writes the frames to `data/frames/<date>/` as evidence, and BLOCKS the upload
  on a fail. The verdict is written to the new `reviewed` column in posts.csv,
  so *"was this post reviewed?"* is answerable from the log — it previously was
  not. Verified against the two real published videos: the dark one FAILS, the
  brighter one PASSES.
  Two bugs in my own checker, caught by its tests: it parsed a stddev key ffmpeg
  never emits and defaulted to a pass (a check that could never fire), and its
  near-white text cutoff reported a frame covered in gold caps as having no text.
- **2026-09-03 — PREFLIGHT NOW BLOCKS ON THE FINAL ATTEMPT TOO.** First live
  evidence the gate works, and that it had a hole. On 2026-09-02 it correctly
  failed a render, forced retries across a 53-minute run, then published the
  failing video anyway — posts.csv shows `reviewed=fail` against a live URL
  (`RsdpWJ4WyPI`). The other QA gates fail OPEN on the last attempt, which was
  the right trade at 3 posts/day. At ONE post a day with quality as the whole
  strategy it is the wrong one: shipping a video we KNOW is defective is worse
  than shipping nothing. It now blocks on every attempt, does NOT fall back to
  the backup bank (backups are older renders of the same pipeline and carry the
  same defect), and skips the day. The story is not consumed — `stories.pick()`
  reads what was LOGGED, so an unpublished script runs tomorrow.

## 2026-09-04 — HOOK FOLLOWER, TTS DRIFT, FREE IMAGE MODELS

- **The hook now holds until it has been SPOKEN, and leads the reader word by
  word.** Owner: *"the hook doesnt stay for long enough to be read, add a
  follower to read step by step."* `HOOK_HOLD` was a fixed 2.2s, set when hooks
  were four words — a 20-word story hook cannot be read in that time. Both the
  hold and the follower are driven by the REAL narration timings (the hook is
  spoken first, so its words are the opening run of `word_timings`), so the
  highlight cannot drift from the voice. Matching is by TEXT, not by count, so a
  TTS engine that splits a token cannot shift the whole follower.
- **The follower is ASS karaoke, not drawtext.** The first attempt positioned
  each word with `drawtext` at `0.62 * fontsize * len(word)` — a monospace
  assumption applied to a proportional font. Rendered, the spacing visibly
  drifted across the line. libass measures the real font and handles centring
  and wrapping. **Verified by rendering and looking at the frame**, not by test
  alone; three separate bugs (a missing `re` import, an unbound variable, and a
  guard that suppressed the karaoke entirely) only surfaced that way.
- **Card and follower are mutually exclusive** — when timings exist the karaoke
  IS the hook, and the static card would stack a second copy of the same words.
- **TTS drift is measured, not guessed.** `scripts/measure_tts_drift.py`
  compares edge-tts WordBoundary offsets against the actual first sound in the
  file, before and after `_master_voice` re-encodes. Two candidate causes: MP3
  encoder delay (~26ms per LAME pass, and there are two), and WordBoundary
  marking synthesis position rather than audible onset. **No correction constant
  has been applied** — the container's proxy blocks edge-tts (SSL interception
  breaks aiohttp), so it runs in CI and the measured value sets
  `REEL_CAPTION_OFFSET`. A guessed offset would be indistinguishable from the
  bug it claims to fix.
- **FLUX.2 is on the same free Cloudflare tier.** `flux-2-dev`,
  `flux-2-klein-9b`, `flux-2-klein-4b` — two generations past the
  `flux-1-schnell` that produced the melted bust. `compare_image_models.py`
  generates the REAL shot lists on each and stacks them side by side. Free.
  Note the 10,000 neuron/day budget is shared, and flux-2-dev is a much larger
  model, so throughput needs measuring rather than assuming.
- **Paid options priced, both declined for now.** Higgsfield $29-49/mo (Plus,
  1,000 credits ≈ 200 videos; we need ~120 clips/mo). Artlist $31.99/mo for
  footage — but its Enterprise API is **music only**, no programmatic footage
  download, which disqualifies it for an automated pipeline. Neither is worth
  buying before the retention read on the stories.
- **2026-09-07 — THE 09-05 OUTAGE WAS MY PREFLIGHT GATE.** Six consecutive runs
  on 2026-09-05 were CANCELLED at the 60-minute job cap and the channel
  published nothing that day; the pipeline step had gone from ~12 minutes to
  ~38. Cause: `preflight.py` ran a separate ffmpeg seek-and-decode for every
  sampled timestamp — six for luminance, six for the contact sheet, two for the
  text measurement, roughly **fourteen decodes per render attempt**, multiplied
  by up to five attempts. A quality gate that costs a day of posting is not a
  quality gate. Now ONE decode pass (`fps=1/N` walks the file once and emits
  every sample), tunable via `PREFLIGHT_SAMPLE_EVERY`.
  Also made the gate exception-safe, which a test caught: `review()` claimed it
  never raises but `_probe_duration` threw on a missing binary. Since the gate
  BLOCKS posts, a failure to measure must WARN, never fail — otherwise a broken
  checker silently stops the channel, which is the exact failure being fixed.
- **2026-09-17 — FIVE LOST DAYS: unbounded subprocess calls.** The channel
  published nothing on 2026-09-05, 09-08, 09-09, 09-10 and 09-13 — five of
  fifteen days. On each, ALL SIX scheduled runs sat at exactly 60:00 and were
  cancelled by the job cap. The signature is bimodal, not a slowdown: a healthy
  post takes 11-17 minutes, a failing day's runs all hit the cap exactly. That
  is a HANG. The pipeline made **38 subprocess calls with no timeout** — ffmpeg
  on a stalled network stream waits forever and nothing under the cap
  interrupts it. `src/proc.py` now injects a deadline on every external process
  (420s default, 90s for probes); all 38 call sites were converted and a test
  fails on any bare `subprocess.run` in the pipeline. Separately,
  `POST_BUDGET_SECONDS` (35 min) stops RETRIES accumulating past the cap — and
  it marks the current attempt final rather than breaking, because breaking
  would abandon the run with nothing published, which is the exact failure
  being fixed.
- **2026-09-17 — THE HOOKS WERE 8 SECONDS LONG.** The retention curves located
  the drop exactly: 10-16% into a ~48s video = **second 4.8 to 7.7**, while the
  hook card still holds to ~9.2s. Viewers were leaving **mid-hook**, not after
  it. All 30 hooks ran 18-25 words — a median of **7.9 spoken seconds**, 22 of
  30 over 7s. Nobody waits eight seconds on Shorts for a payoff. This is
  downstream of my own change: removing the 4-word cap was right (it was built
  on a duration confound) but nothing replaced it.
  Fixed by FRONT-LOADING THE GAP — the payoff line becomes the hook, the setup
  moves into the story. Median hook is now **2.8s**, longest 4.1s, none over 5s.
  The spoken narration is unchanged, because `act1 = hook + ". " + story`; only
  the on-screen boundary moved. Guarded by test: no hook may exceed 5 spoken
  seconds, and none may open on setup.
- **2026-09-17 — THE RETENTION BAR WAS THE WRONG METRIC.** Five days ago I
  reported the story format FAILING at 40% against a 60% bar. That bar was
  wrong, in exactly the way the four-word hook rule was wrong: `avg_view_pct`
  is watched/duration, so it mechanically punishes longer videos.

      STORY posts        n=  3   retention 40%   seconds watched 19.0s
      everything before  n=188   retention 64%   seconds watched 18.0s

  The percentage says the stories are far worse; the SECONDS say they hold
  attention slightly better — and seconds are what the 3,000-watch-hour door
  counts. A percentage target would have killed the format for being long.
  `retention.py` now reports median seconds watched alongside the percentage
  and says plainly which to steer on. **Caveat kept in the code:** YouTube also
  uses completion rate as a Shorts ranking signal, so a low percentage can
  still cost distribution even when seconds are healthy. Report both.
  n=3 on the story side — direction, not proof.
- **2026-09-17 — WHERE THE AUDIENCE ACTUALLY GOES.** Full curve, averaged over
  4 videos and normalised to frame 0: 99% → 85% by 4.8s (healthy — most Shorts
  lose more than that in the first 3s), then **−24% at 4.8-7.2s**, then −15%,
  −14%, −16% through 14.4s, then it FLATTENS at ~35% and decays gently to 18%.
  **Everything after 15 seconds is fine.** The entire loss is the first fifteen.
  The hook fix targets the −24% slice; the 7-15s bleed is still unexplained and
  is the next thing to look at once new data lands.
- **2026-09-17 — THE 7-15s BLEED: THE PICTURE WAS NOT MOVING.** Kept digging on
  the unexplained −15%/−14%/−16% stretch. The answer was already in the repo,
  written by the reviewer that watches every video. Across **206 real reviews**
  in `QA_LOG.md`, `pacing` is the worst-scoring dimension by a wide margin
  (mean **5.4/10** vs 7.9 legibility, 6.3 scroll-stop, 7.0 hook) and the
  most-flagged one (**62 flags**, ahead of everything), with 273 separate
  remarks that frames are "visually identical" or have "no motion".
  Cause was arithmetic, and mine: dropping the statue bookends off the story
  format was right, but it took the slot count from 6 to 4. The 2026-09-17
  production log measures the result — **52.4s of narration over 4 shots =
  13.1 SECONDS on one frame**, against a short-form benchmark of a cut every
  1.5-2.5s. Only 4 clips were fetched (`bg`, `bg1`, `bg2`, `bg3`).
  Fixed by SIZING THE SHOT LIST TO THE NARRATION rather than to a guess:
  `daily_post.background_flavors()` repeats each written beat until no frame
  outstays `MAX_SECONDS_PER_CLIP` (4.5s), capped at `MAX_SHOTS_PER_BEAT` (3).
  Story format goes 4 slots → **12 slots, ~4.4s a cut.** The beats and their
  order are unchanged; each one now gets three angles instead of one long hold.
  Two properties elsewhere make this work, and both are now pinned by tests:
  render.py offsets the pick per slot (`REEL_BG_OFFSET = base + i*7`) against
  backgrounds.py's `(day + offset) % 3` window, so the three slots of a beat
  return three DIFFERENT clips (verified for every day and every retry offset);
  and the camera move is applied per segment, so a 4.4s shot traverses the same
  amplitude 3× faster — which is the direct answer to "no motion".
  **Cost measured before shipping, not assumed:** render time is FLAT in clip
  count — 151.3s at 4 clips, 145.0s at 8, 144.3s at 12 — because each clip is
  trimmed to `dur / n_bg`, so total decode work is set by the output length.
  The only added cost is 8 more stock fetches at ~2.4s each (~19s on a 10m55s
  run). 15 tests. `MAX_SHOTS_PER_BEAT` is capped at the relevance window
  because a 4th request of a query returns a clip already used.
- **2026-09-17 — THE ANTHROPIC API HAS BEEN OUT OF CREDIT SINCE 09-07.**
  Found in the logs while measuring the above, and it is the owner's to fix:
  `Your credit balance is too low to access the Anthropic API`, 51 occurrences,
  first on **2026-09-07**. Consequences, in order of damage:
  1. **Visual QA has been blind for 11 days.** On an API error it records
     `hook_strength=5.0 text_legibility=5.0 pacing=5.0 scroll_stop=5.0` and
     `verdict=flag`, then the pipeline treats it as a non-blocking issue and
     publishes (`pass=True severity=low`). The gate the owner asked for
     ("actually watch the videos") is off, and its scores are placeholders —
     do not read any all-5.0 row in `QA_LOG.md` as a review.
  2. `reply_to_comments.py` (Haiku) cannot run its receptivity screen.
  3. Generated content (`content.py`, Opus) would fail outright. The channel
     only kept posting because the story bank bypasses Claude entirely — which
     is the reason posts resumed at all on 09-14.
  Preflight (`scripts/preflight.py`) is pure ffmpeg and is unaffected, so the
  `reviewed` column in `posts.csv` is still meaningful. Nothing in the code
  can fix this; it needs credit on the account.
  **What I did fix in code:** `visual_qa.py` now returns `verdict="unreviewed"`
  with **no scores at all** on every path where no review happened (API error,
  frame extraction failure, empty frames, unparseable reply), and `QA_LOG.md`
  writes `NOT REVIEWED — no scores were produced` instead of a row that looks
  like a verdict. It still does not block the post: a paid reviewer being
  unreachable is not evidence the video is bad, and preflight (free, ffmpeg)
  is the gate that blocks. Tests pin both halves.
- **2026-09-17 — HIGGSFIELD IS NOT FREE. Re-tested, not assumed.** Owner asked
  whether we can start using it now that it's free. Checked the live account:
  **free plan, 4 credits**, and a real generation attempt
  (`gpt_image_2_5`, 9:16) returns `Requires basic plan or higher` — same wall
  as before. Nothing was spent. What is actually free is a **3-day MCP trial,
  100 credits, card required, auto-renews at $49/mo unless cancelled**.
  Verified pricing: image 1 credit (was 0.5), 6s clip 6 credits, so a 7-scene
  animated story ≈ **49 credits**. At 1 post/day that is ~1,470 credits/month
  → **Ultra, $99/mo annual**; Plus (1,000) covers only ~20 videos/month.
  **STRUCTURAL LIMIT, recorded so it is not rediscovered:** Higgsfield reaches
  this project through an MCP connector in the CHAT SESSION, not an API key the
  GitHub Actions runner can hold — and the trial states its credits "exist only
  in the MCP". The bot cannot call it unattended. Any use is me generating
  scenes in session and committing them, the `assets/guide/` pattern. Story
  scenes are story-specific, so the cost recurs per video and never amortises.
  `docs/animated_story_spec.md` corrected with these verified numbers.
- **2026-09-17 — CORRECTION: HIGGSFIELD *CAN* BE AUTOMATED. It has a REST API.**
  Earlier today I recorded that Higgsfield could never be a pipeline dependency
  because it only reaches this project through an MCP connector in a chat
  session. **That was wrong** — the owner supplied the docs for
  `api.higgsfield.ai`, which authenticates with a server-side
  `Authorization: Key KEY_ID:KEY_SECRET` header. A GitHub Actions runner can
  hold that. The MCP finding still stands for the *trial credits*, which are
  MCP-only by Higgsfield's own wording; it does not stand for the product.
  Built `src/kling.py` against `kling-video/v3.0/std/text-to-video` and wired
  it into `backgrounds.py` ABOVE the generated-still source — because a
  generated still with a Ken Burns push is exactly what the owner rejected
  ("I mean like actual animated videos... not just a still video of water").
  **Design that keeps the bill down:** the model's `multi_prompt` takes up to 6
  sub-shots with their own durations and `multi_shots` cuts between them. Since
  `background_flavors()` now asks for the same beat query in three consecutive
  slots, the first generates ONE 15s multi-shot master and the other two are
  cut out of it for free. A four-beat story is **4 requests, not 12**.
  **Guards, because Higgsfield publishes NO price for this endpoint:**
  `REEL_KLING_BG` must be 1 AND `HIGGSFIELD_API_KEY` must be set (a key alone
  does nothing — adding the secret must not start billing); a half-pasted key
  without the `:` is refused rather than sent; `KLING_MAX_BEATS_PER_RUN`=4 caps
  generations per process; `KLING_BEAT_DEADLINE`=420s bounds the wait so a
  queued job cannot repeat the five-day hang; any failure returns None and
  falls through to the stock chain. 23 tests, none touching the network.
  **Left OFF.** It needs a key the owner creates and a price they have seen.
- **2026-09-18 — NO MORE PAID CLAUDE API.** Owner: *"i dont want to pay for the
  separate claude api anymore and i just want to use higgfield."* Done — the
  pipeline now runs to completion with no `ANTHROPIC_API_KEY` at all.
  `src/llm.py` is the single switch (`available()` / `reason()` /
  `skip_note()`), plus `LLM_DISABLED=1` to force the no-API path while the
  secret still exists. **The rule everywhere: ASK BEFORE SPENDING, and when
  calls are off, SKIP AND SAY SO — never call-and-catch, never substitute a
  made-up value.** That is what produced 51 runs of fabricated `pacing=5.0`.
  What changed, feature by feature:
  * `content.py` raises `ContentUnavailable` (a named error naming the fix),
    and `daily_post` treats it as "no script today" — a clean stop, NOT a
    render failure that would burn 5 attempts and the backup bank.
  * `visual_qa` returns `unreviewed` with **no scores**, and no longer even
    extracts frames.
  * `qa_check` reports "vision check skipped; ffmpeg checks only" — reduced,
    not passed.
  * `reply_to_comments` exits without posting and marks nothing as replied, so
    the backlog survives.
  * `strategy_loop` leaves `data/strategy.md` alone; stale beats empty.
  * `check_secrets`: ANTHROPIC_API_KEY is now **optional** (a missing key is a
    choice; a present-but-bad key still fails the run). It used to exit 1 and
    would have failed every run.
  * `_add_to_backup_bank` skips instead of raising — only the generator can
    fill that bank.
  **THE RUNWAY IS NOW THE WHOLE CONTENT SUPPLY.** `validate_stories.py` prints
  unposted-script count every run and warns at `STORY_LOW_WATER` (7). **13 left
  today.** When it empties the channel stops posting — scripts are written by
  hand in session (on the owner's Claude subscription, not the API), which is
  also doctrine: nothing spoken is model-generated.
  `data/costs.json`: the $3/mo API line is moved to `cancelled` (not deleted).
  Monthly burn $28 → **$25**. 18 tests. Suite 530.
- **2026-09-18 — HIGGSFIELD VIDEO ANALYSIS IS FREE, AND IT FOUND A REAL BUG.**
  Tested `video_analysis_create` on a published Short (y-qAVFf8DRU) on the FREE
  plan: accepted, no paywall, completed in 80 seconds, returned a
  scene-by-scene breakdown with shot types, visual descriptions and the audio
  over each. It watches the WHOLE video; the paid Claude reviewer only ever saw
  4 hook frames plus 2 body frames.
  **What it found:** two of the four b-roll beats returned completely unrelated
  stock. "a name written on paper, hand still resting on it" got a **snow-capped
  Mount Fuji reflected in a lake**. "a table set for two with one place
  untouched" got **six shots of motocross riders crashing**, playing under the
  line *"The most quoted man in Rome, filing himself in the failure column."*
  Only beats 1 (rain on a window) and 4 (a candle) were right.
  Caveat: MCP-only, so a runner cannot call it — this is a check I run in
  session, not a pipeline stage.
- **2026-09-19 — TWO DAYS DOWN. THE TIMEOUT I ADDED TO FIX THE LAST OUTAGE
  CAUSED THIS ONE.** No posts on 09-18 or 09-19. Every scheduled run since
  **09-18 01:07** failed, all at the same place:
  `subprocess.TimeoutExpired: ffmpeg ... timed out after 420.0 seconds`.
  **Root cause 1 — a number I guessed from the wrong benchmark.**
  `PROC_TIMEOUT=420` was sized from a local measurement I took at
  `REEL_X264_PRESET=ultrafast` + `REEL_CRF=30`. Production encodes at
  `-preset slower -crf 16`, which is an order of magnitude slower — the
  09-17 production log shows ~10 minutes between the last background fetch and
  QA. My own comment in `proc.py` read *"generous enough for a full render
  (measured at 3-5 minutes)"*. **Bounding a call was right; guessing its cost
  from a benchmark at different settings was not.** The main encode now has its
  own `PROC_RENDER_TIMEOUT` (1200s), passed explicitly, sized so
  `(POST_BUDGET − 600) + RENDER_TIMEOUT + tail < 60 min` — pinned by a test,
  because the old job-cap test multiplied attempts by `DEFAULT_TIMEOUT`, a
  number renders never obeyed.
  **Root cause 2 — the "self-healing" loop only healed QA failures.** The
  render call was bare, so the timeout escaped the attempt loop and killed the
  run outright: no retry, no backup bank, nothing published. A render that
  crashes is now a FAILED ATTEMPT — it retries with corrections, and on the
  last attempt falls through to the backup bank instead of returning empty.
  **NOTE FOR NEXT TIME: this is twice that a fix for an outage has caused the
  next one.** Both times the mechanism was the same — a guard whose threshold
  came from a measurement taken under different conditions than production.
- **2026-09-19 — THE ENCODE PRESET WAS THE BILL, NOT THE CLIP COUNT.**
  Benchmarked properly this time: same graph the pipeline actually renders
  (52s, 1080×1920, 12 inputs, grade + atmosphere + text), at PRODUCTION
  settings.

      preset   crf   render     file     SSIM vs crf16
      slower   16    747.5s   573 MB     —      (shipped until today)
      medium   18    237.4s   264 MB     0.938
      fast     20    181.6s    69 MB     0.920

  **The clip count is not the cost: 4 clips 729.1s vs 12 clips 747.5s.** My
  09-17 claim that render time is flat in clip count was RIGHT; the absolute
  numbers I quoted alongside it were not, and those were what mattered.
  `slower`/16 spent 3.1× the time producing a 573 MB file that YouTube
  re-encodes on arrival and discards. Worse, it broke the retry design: at
  747s a render, only **two** attempts fit in `POST_BUDGET_SECONDS`, so the
  five-attempt self-healing loop was a two-attempt loop — and it ran the encode
  right up against its deadline, which is what took the channel down.
  Default is now **`medium`/crf 18**: 3.1× faster, 8 attempts fit, 5× deadline
  headroom. SSIM 0.938 understates it — grain is random noise that differs
  between encodes and SSIM punishes the mismatch; frames were compared through
  the iPhone crop and text, grade and vignette are identical.
  **Revert with `REEL_X264_PRESET=slower REEL_CRF=16`, no code change.**
  A test now refuses any preset that has never been benchmarked, and fails if
  the default is too expensive for the attempts the loop is configured for.
- **2026-09-23 — THE CHANNEL WAS STUCK ON ONE STORY, BY MY OWN GATE.** Posts
  09-19 and 09-21 only. On 09-22 four runs each went green in ~26 min and
  published nothing: `preflight: opening frame is a wall of text (39%)`. The
  story was `end_of_the_couch` — hook 43 characters. The "text" measure counts
  pixels brighter than luma 165, and the opening shot is "a crowded warm room
  seen from the doorway". A lit room reads as a text wall; every retry renders
  the same clips, so 5/5 blocked. **A blocked story is not consumed, so it came
  straight back as the next pick: the channel would have stayed silent
  indefinitely.** The check is now a WARNING, not a block — a heuristic that
  cannot tell text from a warm room must not be able to stop the channel. What
  it existed to catch (the 11-line hook) is prevented upstream by
  `test_story_hooks_do_not_fill_the_frame`, which measures real wrapped
  geometry. The luma floor still blocks: that one measures what it claims to.
  **Third time a guard of mine has taken the channel down.** Same root every
  time: the threshold was never tested against the footage production uses.
- **2026-09-23 — KLING WORKS ON THE BOT.** The owner added the
  `HIGGSFIELD_API_KEY` secret. The `kling-smoke` workflow (run 35806145749) made
  one request: 15.0s 9:16 master (720×1280), cut into three 1080×1920 5s shots
  in ~3.5 min. The key and request format are proven against the real API.
  Looked at the frames: wide / push-in / close on the right beat — a lit, clearly
  visible bedroom, the literal scene doctrine §6 asks for. Known limits: output
  is 720p upscaled to 1080p, and the close shot's man is not quite the same
  person as the wide shots. The daily bot is still OFF until the repo variable
  `REEL_KLING_BG=1` is set; I can't set repo variables from here. Cost per
  request is not visible from here — the MCP account still shows 4 credits, so
  the API key bills a different balance.
- **2026-09-23 — KLING COSTS ~$1 A REQUEST; DEFAULT IS THE OPENING BEAT ONLY.**
  Owner reported the smoke test at about a dollar. Every beat = ~$4/video,
  ~$120/month; opening beat only = ~$1/video, ~$30/month. The retention curve
  puts all the loss in the first 15 seconds, so `KLING_MAX_BEATS_PER_RUN`
  defaults to 1: beat 0 is generated (three cuts from one master), later beats
  use stock. Raise to 4 for fully generated videos. Still inert until the repo
  variable `REEL_KLING_BG=1` is set. Logged as an ESTIMATE in costs.json.
- **2026-09-23 — WAN 3.0 + KLING 2.5 ON THE BOT: FIRST STORYBOARD RENDERED.**
  Owner has both at a 7-day discount (Wan $0.03/s, Kling 2.5 $0.021/s) and
  asked to try them and plan storyboards. Model docs pulled on a runner:
  Wan 3.0 = `alibaba/wan-3.0/text-to-video` (native 9:16, 2-30s);
  Kling 2.5 = `kling-video/v2.5-turbo/standard/image-to-video` (its
  text-to-video has NO aspect_ratio, so every Kling shot starts from a 9:16
  `higgsfield-ai/soul/standard` still). `src/hfgen.py` + `data/storyboards.json`
  + `storyboard-test.yml` rendered storyboard #1 (`before_breakfast`): **8/8
  shots, 35s, 13 requests, ~$1.** Every shot is on-script, lit, vertical — a
  step change from stock. Seen in the frames, needs fixing before air:
  (1) the match cut is not a match — shot 1 is a doorway wide, shot 2 a
  centred frontal; the prompts need identical framing language;
  (2) identity drifts — Marcus in shots 2 and 5 are different men, the modern
  man's face changes in shot 6, and shot 7 (Wan, no cast) is a stranger in a
  white shirt. A seed does not hold identity across different prompts.
  Five storyboards in `docs/storyboards.md` await owner approval of the
  trimmed scripts; `know_nothing` held back (truncated quote changes meaning).
- **2026-09-24 — STORYBOARDS ARE LIVE ON THE BOT, AND EVERY VIDEO WAS PURPLE.**
  Owner on the first rendered board: *"the story board looks promising. Work
  now"* — taken as approval of the five boards and their trimmed scripts
  (`know_nothing` still held). What shipped:
  * `data/storyboards.json`: all five boards, `status: approved`, with the
    rough-cut fixes — each match cut shares one framing string verbatim; each
    character has a detailed fixed look + seed; fewer full-face ancient shots;
    every modern-man shot goes through Kling with his look (no strangers).
  * `data/stories.json`: the five stories now speak the trimmed 30-34s scripts
    (originals kept under `original`, never deleted).
  * `daily_post` + `src/storyboard.py`: a story with an approved board gets its
    shots generated in parallel (4 at a time, 360s per-shot deadline, ~12 min
    worst case — fits the job cap), timed so the quote shot starts exactly when
    the quote card appears (`REEL_BG_SECONDS`, proportional per-shot lengths in
    render.py). A failed shot keeps its slot and falls back to stock b-roll.
    On by default when the key exists; `REEL_STORYBOARDS=0` switches it off.
  * **THE PURPLE.** Rendering the board end-to-end locally showed the warm,
    well-lit generated footage coming out dark magenta. Cause: the bloom and
    haze used `blend=all_mode=screen`, which on YUV screens the CHROMA planes
    too. Measured: neutral grey (128,128,128) -> (204,126,216); orange
    (192,96,32) -> PINK (235,80,123). Every short the channel ever made carried
    this cast; Higgsfield's analysis of a published post called its sky
    "purplish-gray" and "deep indigo to faint magenta". Fixed: luma-only screen
    with the base's own chroma (`c1_expr=A:c2_expr=A`) — orange stays orange.
    (First attempt, `c1_mode=normal:c1_opacity=0`, came out GREY — opacity 0 is
    ignored. Caught by looking at frames, not by the grey-only unit test.)
    Storyboard footage also sets `REEL_BG_GENERATED=1` so the stock grade stops
    darkening already-graded footage twice. Pinned by a test that renders the
    real blend on an orange frame.
- **2026-09-24 — ONE TEXT AT A TIME.** Owner: *"We have the hook tts displayed
  double one with white blackoutlined text and one with white gold larger text
  it should be just one."* The hook line and the word-by-word captions both
  showed the hook's words. The old guard skipped the first N caption words by
  COUNTING, which broke whenever the voice tokenised the hook differently from
  the script. Now decided by TIME: the hook line holds until the next spoken
  word begins and ends exactly there; captions start from that word. The
  frame check also caught the hook line running off both edges under the
  iPhone crop ("reading tomorrow's peopl") — its side margin was 90px against a
  120px crop; now 160px (`REEL_HOOK_MARGIN`).
- **2026-09-24 — HUMOUR: FIRST FUNNY SHORT DRAFTED.** Owner: *"Humor might be
  just what we need to get more attention. Lets try it."* Doctrine §9 added
  (deadpan, the joke is on the problem's size, never the viewer). `earthenware`
  storyboarded as a deadpan comedy, **status: draft** — the bot generates only
  approved boards, and the story bank keeps the old script until the owner
  approves the new one. Fact fixed on the way: the thief came through the
  DOOR (Discourses I.18, Long), not the window the bank's version said.
- **2026-09-24 — THE VOICE READS THE QUOTE; THE CARD FOLLOWS IT.** Owner:
  *"The end quote honestly feels almost annoying to read when im trying to
  listen to what the voice is saying we need to either remove the quote or
  have it show later and also talk over it and have it be followed in."*
  Chose the second: act 3 now opens with the voice reading the quote (after a
  0.7s breath, `REEL_QUOTE_BREATH`, replacing the 2.4s silent read beat). The
  quote shows ONLY while it is being spoken, filling word by word in the quote's
  serif with the author credit beneath, and disappears at the next spoken word,
  where the lesson's captions take over (`REEL_QUOTE_SPOKEN`, render.py
  `_phrase_times` + `_quote_karaoke_event`). One text on screen, and it is the
  one being heard. If the quote's words can't be found in the narration the old
  static card is used rather than nothing. This reverses the 2026-08-07 silent
  read beat, which solved the same complaint the other way; the reason it came
  back is that the card then stayed up under the whole lesson.
- **2026-09-25 — AI-VIDEO GLITCH AUDIT + A FREE CHECK BEFORE EVERY PAID CALL.**
  Owner: *"Find issues with our most recent posts ... Check for weird ai video
  bugs like double hands, writing properly and make sure all videos we create
  are improved by making better prompts before using tokens on higgsfield."*
  Reviewed every generated shot at FOUR moments (glitches appear mid-motion)
  plus Higgsfield's free scene analysis of both aired storyboard posts.
  Found: near-frozen clips from "stays completely still"; a candle fused onto
  a walking stick; a ghost blob on a bedroom wall; a dropped mirror
  reflection; a glass lantern in Rome; **in the AIRED posts** a "bronze stylus
  on wax" rendered as an ornate fountain pen, Seneca writing in a notebook and
  a leather-bound journal before a chalkboard, the modern man writing on the
  sticky note; and before_breakfast's resolution shot airing as *distress*
  (head in hands) instead of relief. Plus a cost bug: any Kling shot planned
  over 5s was billed as a 10s clip. No extra fingers seen — but the analyser
  is not a hand inspector, so that is reassurance, not proof.
  Built `src/prompt_lint.py`, run FREE before any Higgsfield call and in CI:
  ERROR (refused, slot falls back to stock) on visible writing/text, mirrors,
  stillness without a camera move, Kling >5.5s, anachronisms in ancient shots
  (incl. pen/notebook/journal/book/chalkboard), and resolution shots that don't
  name the facial expression; WARN on two held objects, fine finger work,
  crowds. Every prompt is hardened: anatomy + no-lettering guard, an explicit
  ancient-writing-tools/lighting guard for antiquity, Kling `negative_prompt`
  (extra fingers, fused fingers, duplicate person, text, morphing...), and a
  camera move on every Kling motion. All six boards rewritten to pass.
  `daily-short` now saves each post's generated shots + a 4-moment review sheet
  as an artifact (`storyboard-shots`, 30 days) so what actually aired can be
  inspected — previously the shots were discarded after render.
- **2026-09-28 — THREE SILENT DAYS: A "HELD" STORY WAS NEVER HELD.** Owner:
  *"Why did we stop posting?"* No post 09-26/27/28; every run green. The bot
  was stuck on `know_nothing` — the story I said on 09-23 I was holding
  (truncated quote changes Epictetus's meaning). The hold lived only in
  `docs/storyboards.md`; nothing stopped the bot picking it. With no storyboard
  it used stock gym footage, rendered at 12.4% luma, and preflight (18% floor)
  blocked all five attempts, every run. **Two more bugs made it a jam, not a
  miss:** (1) preflight failures never reached `_apply_corrections`, so all
  five retries re-rendered the identical dark frame; (2) a blocked story is
  not consumed, so it came back as the next pick forever — the SAME trap as
  the 09-22 "wall of text" jam. No Higgsfield money spent (stock story), and
  the misquote never aired. Fixed: `know_nothing` has `"hold"` in
  `data/stories.json` and `pick()` skips held stories; "too dark" retries now
  lift `REEL_BRIGHTNESS` +0.07/attempt, zero extra darkening, new clips; a
  story fully blocked on `STORY_MAX_BLOCKS` (2) separate runs is logged to
  `data/story_blocks.csv` and skipped. **Standing rule: a decision to hold,
  pull, or change something must be made in the data the bot reads, never
  only in a doc.**
- **2026-09-28 (later) — POSTED, BUT THE LOG ROW WAS LOST; AND HIGGSFIELD IS
  OUT OF CREDIT.** The verification run published `the_fifth_hour`
  (https://youtube.com/shorts/rrv6nff14Hs, preflight PASS 25.9% luma) and then
  failed to push: it was queued behind a scheduled run, checked out the commit
  it was triggered at, and its QA_LOG.md append conflicted on rebase. The
  posts.csv row was lost, so the bot would have posted the same story again.
  Row restored by hand. Fix: `.gitattributes` merges the append-only logs
  (QA_LOG.md, posts.csv, story_blocks.csv, replied_comments.csv) by UNION, so
  concurrent appends keep both sides — proven with a real rebase. **Also:
  the Higgsfield API returned `not_enough_credits`** — only 1 of 8 storyboard
  shots generated; the other 7 fell back to stock (by design, the post still
  went out). Storyboards need a top-up to continue. The YouTube thumbnail
  upload also returned 403 "can't be set for the specified video" on this run —
  watch whether it repeats.
- **2026-09-29 — HIGGSFIELD OFF. TOO EXPENSIVE FOR THE VIEWS.** Owner:
  *"Higgsfield is too expensive for the views we are getting."* ~$1-2 a video
  against 5-40 views; credits ran out 2026-09-28. `REEL_STORYBOARDS` now
  defaults OFF (a key alone never spends); `REEL_KLING_BG` was already off.
  Code, boards and the free prompt checker are kept — `REEL_STORYBOARDS=1`
  turns it back on if views justify it. Posts use stock b-roll again, which
  still carries the relevance bug (Mount Fuji / motocross on unrelated lines).
  Moved to `cancelled` in costs.json. Monthly burn back to $25.
- **2026-09-29 — FREE AI STILLS INSTEAD (option 2).** Owner chose free
  Cloudflare FLUX stills over stock after dropping Higgsfield. Storyboard
  stories now get one still per shot from the SAME board descriptions,
  character look + seed, anatomy/period guards and prompt check (video-only
  rules skipped); stories without a board get stills from their b-roll lines
  (`REEL_IMAGE_BG=1`). Stills are cached per (prompt, seed) so QA retries reuse
  them instead of burning the 12/run budget into stock. Composition asked
  vertical/centred (FLUX schnell is square, centre-cropped). The Aug-25 "AI
  stills caused a 3.8x drop" comment is corrected in the workflow — that
  attribution failed re-checking. `bg_source` per post makes it measurable.
- **2026-10-01 — NO SHAKING STILLS.** Owner: *"I dont like the shaking images
  remove that."* Cause: ffmpeg zoompan moves in whole-pixel steps, so a slow
  push on a still judders — and stills were zoomed TWICE (imagegen's still→clip
  step, then render.py's per-segment move). Both removed for generated stills;
  stock video keeps its per-segment move. Measured on a real still clip:
  frame-to-frame change 0.001 (steady).
- **2026-10-01 — QUOTE AUDIT AGAINST THE REAL TEXTS: SOME AIRED QUOTES WERE
  NOT VERBATIM.** Built `scripts/fetch_sources.py` (Long's Marcus Aurelius,
  Long's Epictetus, Gummere's Seneca, from Wikisource, saved to
  `data/sources/`) and `scripts/validate_quotes.py` (word-for-word check,
  ignoring only case, punctuation, spacing and footnote numbers). Aired and
  wrong: `wrote_off_the_man` — "Be content then in the rest of thy life" is
  NOT in Meditations 8.1 (half-invented); `ran_out_of_room` dropped "of this";
  `failure_column` cut "Annaeus Serenus… in spite of my wishes" unmarked;
  `same_hospital` changed "and" to "I am"; `the_fifth_hour` cut "he said"
  unmarked. Unaired and fixed: `earthenware` was a paraphrase, now Long I.18
  verbatim ("To-morrow, I said, you will find an earthen lamp; for a man only
  loses that which he has."). All came from memory. **Now enforced by a test:**
  no unaired quote can air unless found verbatim, or carries an explicit
  `quote_unverified` flag (sources not yet downloaded: Diogenes Laertius,
  Tacitus, Gellius, Seneca's dialogues). The aired videos remain live — owner's
  call whether to unlist them.
- **2026-10-01 — PIVOT TO STOIC EDITS (built; awaiting preview approval).**
  Owner: *"The posts are still a little bit boring ... pivot this channel to a
  more stoic-edits style with a larger focus on cool stoic visuals rather than
  explaining a boring story. I want grand music that is trending on top of
  motivational videos of people who preach stoicism in the background."*
  Built the same look with what we are allowed to use: **not** other
  creators' motivational clips or commercial/trending songs — YouTube's
  reused-content policy refuses monetisation for compilations of others'
  footage, and Content ID claims/strikes commercial songs; the upload API also
  cannot attach the app's trending sounds.
  * `data/edit_quotes.json` — 23 short quotes, every one VERBATIM against the
    downloaded source text (5 of my 28 candidates failed and were dropped).
  * `src/epic_music.py` — 13 Kevin MacLeod orchestral tracks (CC BY 4.0,
    credited in the description), each starting 2s before its measured
    loudest 22s. Found: the old music bed had been a SYNTHETIC DRONE for weeks
    (Pixabay music API 404) — a big part of "boring".
  * `src/edits.py` + `"edit"` style pack — ~12-15s: 1.2s music + first shot,
    big caps hook, the quote spoken and followed word by word; monochrome
    high-contrast grade; 8 visuals at ~1.6s each — real stock VIDEO from short
    keyword searches, free AI stills only for `still:` shots (statues,
    antiquity); music at 38%.
  * `edit-preview.yml` + `DRY_RUN` — renders the next edit with the full real
    pipeline and uploads nothing. Live bot pinned to `REEL_FORMAT: "story"`
    until the owner approves the preview.
- **2026-10-02 — STOIC EDITS ARE LIVE.** Owner approved the edit preview:
  *"switch the format"*. `daily-short.yml` now sets `REEL_FORMAT: "edit"`.
  Preview 5 (Marcus Aurelius 10.16 over "Heroic Age", 12.6s) after four
  fix rounds: all 8 visuals cut (was 4), caps hook 96px / quote 84px, hook
  clears before the quote, stock must be tagged with every query word (else
  Pexels, then a loose match), off-tone tags filtered, first second of long
  stock clips skipped (fade-from-black), music no longer cut with the last
  word (that silent tail was on EVERY format — fixed for all), 2s music tail
  on edits, Kling forced off for edits. Bank: 23 verified quotes at 1/day ≈
  3 weeks; stories are the automatic fallback. Revert = set REEL_FORMAT back
  to "story" (a data change the bot reads, not a doc note).
- **2026-10-05 — MUSIC: owner rejects the Kevin MacLeod tracks; voice must sit
  above the music.** Owner: *"the music you chose sucks"* and asked for: Me and
  the Devil (slowed), You Aren't Trying, Freedom (instrumental), Hans Zimmer
  Stay / No Time for Caution / Where We're Going, God's Promise (sped up),
  L'Amour Toujours (instrumental), on condition they "can't be copyrighted".
  They can't be made safe: all are under copyright and Content ID matches the
  slowed/sped/instrumental versions too. Bot-uploaded = claim (owner gets the
  revenue or blocks). The ONLY legal route to those exact songs is the in-app
  Shorts sound picker (rights holder takes ~50% of that Short's revenue), which
  the upload API cannot do. Asked the owner which path to take (pending).
  * Voice: music now DUCKS under the voice (sidechain, ratio 1.6 ≈ 8 dB under
    words, full in the lead-in and tail). All formats.
- **2026-10-08 — MUSIC: owned originals in the style of the owner's songs.**
  Owner: *"i cant find any good music besides the ones i listed we have to
  find a way to use them royalty free versions"* (also added Chubina (slowed)
  by East Duo; asked whether the songs could be downloaded into the repo or
  posted through his account: no — downloading changes nothing about who owns
  them, the repo is public, and the API cannot use the in-app sound library).
  No royalty-free version of a copyrighted song exists, so: ORIGINAL tracks in
  each song's style, generated free with ACE-Step 1.5 (MIT; its makers allow
  commercial use; trained on licensed + royalty-free music). Text prompts
  describe sound only (no titles, no artists, no reference audio; enforced by
  tests), provenance kept per track. `data/edit_music_styles.json` = 9 styles;
  `make-music.yml` generates them in parallel on free runners. Every track
  starts `"approved": false`; Kevin MacLeod stays on air until the owner
  picks numbers from the sampler. Rotation = playlist shuffle (owner: "shuffle
  them").
- **2026-10-09 — ONLY THE REAL TRENDING SONGS; ASSISTED POSTING IS LIVE.**
  Owner: *"If not then we have to find a way to use the YouTube Audio Library.
  I want the trending audios i mentioned anything else is not good enough."*
  The sound-alike originals were stopped before any were committed (generation
  cancelled). Do NOT offer generated/royalty-free substitutes again unless he
  asks. The only legal route to those songs is the Shorts sound library in the
  YouTube app (rights holder shares that Short's revenue; no claim), which the
  API cannot reach, so: `POST_MODE=assist`. The bot renders each video with the
  voice only and queues it as a GitHub release (song to add, volume 100/25,
  title to paste); he posts from the app; `adopt.yml` (every 30 min) adds the
  description + journal link, tags, thumbnail, comments, logs posts.csv and
  prepares the next one. The bot no longer uploads on its own, and the backup
  bank is not used in this mode (baked-in music is what he ruled out). If he
  wants auto-posting on days he does not post, that needs his say-so.
- **2026-10-09 — FIX: half the live edits aired GREEN.** Found while checking
  the first assisted video: the grade experiment (src/experiments.py,
  round-robin warm_gold / obsidian on EVERY post) ran after the edit's
  black-and-white step, and warm_gold on a black-and-white frame is olive
  green. Measured on YouTube's own frames: 2026-10-02, 04, 06 and 08 are
  tinted (U~122, V~125; neutral is 128), the other four are fine. Mono is now
  the last colour step (test renders a coloured frame through each grade +
  mono and requires grey). The two queued videos had the bug and were
  withdrawn and re-rendered. The 4 tinted posts are still live (owner's call).
- **2026-10-12 — "Comment done" makes adoption instant.** Measured: GitHub
  ran the half-hourly `adopt.yml` cron only every 3-10 hours (13 runs in 2.5
  days), so a video's description, journal link and comment could lag the
  owner's post by hours, against the "30 minutes" the release notes promised.
  Issue #50 ("Posted a video? Comment done here") now triggers adoption at
  once (owner's comments only), retries ~3 min while YouTube lists the
  upload, and replies with the link. Release notes link to it, and the
  release step re-renders instructions for already-queued videos. The cron
  stays as the backstop. The owner had not posted since 10-09 as of 10-12;
  the bot keeps 2 videos ready and does not post on its own.
- **2026-10-12 — ASSISTED POSTING RETIRED; AUTOMATIC POSTING IS BACK.**
  Owner: *"the YouTube app's sound library is too much of a hassle lets pivot
  and remove this way of doing things"*. Removed completely: src/assist.py,
  assist_release.py, adopt_uploads.py, adopt.yml, the release queue, the
  trending-song list; issue #50 closed. daily_post.py is byte-identical to its
  pre-assist version; the bot uploads directly again (1/day). He never posted
  one of the queued videos (10-10..12: nothing aired).
  Asked which music automatic posting should use. His answers:
  * *"AI tracks in your songs' style"* — one ORIGINAL track per song he named
    (data/edit_music_styles.json), made free with make-music.yml (ACE-Step
    1.5); he picks from a sampler and ONLY his picks air (edit_music.json
    `approved`). This supersedes the 10-09 "only the real trending songs / do
    not offer substitutes" entry: he chose it when asked. Newest wins.
  * *"Post with the old music now"* — posting resumes immediately with the
    Kevin MacLeod tracks (the fallback in edit_music), switching to his picks
    once approved.
- **2026-10-18 — CADENCE 1/day -> 2/day.** Owner: *"Bots looking alive again
  lets try to see if we can push it more"*; asked, he chose **2 a day** over 3
  (repetitive-content risk) or 1. Why now: the last three edits (10-16/17/18:
  495 / 633 / 496 views) beat every earlier edit (5-142) after six straight
  days of daily posting. Supersedes the August "cut 3/day -> 1/day" entry for
  the edit format. The second post waits for the afternoon slot (>= 15:00 UTC)
  so the two are spread, authors rotate so back-to-back posts differ, and the
  verified quote bank is refilled to cover the higher burn.
- **2026-10-19 — SILENT FAILURE FIXED: a whole day posted nothing.** All five
  runs re-picked the same edit (begin_at_once), the preflight gate blocked
  every attempt as too dark (28.1/255, identical each time) and every run
  still reported "success". Root cause, long-standing: the "too dark" retry
  raised REEL_BRIGHTNESS, which only the thumbnail reads; the video grade
  takes its brightness from the date-rotated _GRADES preset, so retries
  changed nothing (likely also behind the September "too dark" story blocks).
  Fixes: the retry raises REEL_BRIGHTNESS_LIFT, which the video grade uses
  (+0.08 a step, cap 0.30; first renders unchanged); edits get the stories'
  jam protection (data/edit_blocks.csv, set aside after 2 blocked runs);
  MIN_GAP_HOURS=6 keeps posts apart even when a manual run lands near a cron.

- **2026-10-21 — AGENTS: in the cloud, driving Chrome on the owner's PC.**
  Asked where autonomous agents should run, the owner chose **the cloud** (they
  run with the PC off and need no install). Asked what they should do, the
  owner skipped the offered jobs (daily check-up, weekly report, quote refill),
  so none were created. The answer was *"I want it to use my desktop pc to
  acces chrome and do tasks on the internet"*. Not linked yet. It needs the
  Claude desktop app on the PC, signed in, with Settings → This computer →
  Computer use on; the Claude in Chrome extension (plain computer use can
  only LOOK at a browser, not click in it); and this session linked to the PC
  (claude.ai composer + → Devices). Tasks that use Chrome only work while the
  PC is on, awake and has the app open. **Credentials stay with the owner:**
  an agent never creates, reads or copies API keys or passwords through the
  owner's browser. It would see them, which breaks the never-in-chat rule
  (ElevenLabs CLI, HF key).
- **2026-10-21 — HQ APP: the owner's live view of every agent.** Owner:
  *"create an app that shows me all the agents working in real time on this
  project in a nice UI I can observe the work being done like the leader of a
  buisness ... make it avaiable as an app on my phone I can watch and give my
  feedback on things."* Built https://claude.ai/artifact/8MtajequXptMk8RUQnSsmx,
  pinned in the owner's Claude sidebar. Tabs: Now (what Claude is doing,
  decisions waiting, who is working, alerts, next quote on air), Team (Claude
  sessions live, helpers, studio bots, scheduled agents), Channel (subs, views,
  monetization goals, latest Shorts), Log (the owner's messages and Claude's
  answers, past decisions, activity). **Decisions for the owner go in the app's
  `asks`, not only in chat; feedback from the app arrives as comments sent to
  Claude.** Every session reports into it (CLAUDE.md "HQ app").
  The **HQ sync** scheduled task (`trig_01SkthKZdtqimpWg4VpNVUrV`) was created
  on Claude's own initiative so bot status stays fresh between chats: it runs
  6×/day, sends no notifications, and costs a little plan usage per run.
  Pause or delete it from claude.ai scheduled tasks if unwanted.
- **2026-10-21 — VOICE: Brian narrates every post.** The owner picked
  "Switch to Brian" in the HQ after watching the same quote read by Steffan
  and by Brian (ElevenLabs), back to back. This was gate 4 of the 2026-10-20
  ElevenLabs entry, so all four gates are now passed. `ELEVENLABS_POSTS_PER_DAY`
  is "4" (every post plus a same-day backup) and ONE narrator still holds:
  Steffan is only the fallback if ElevenLabs fails or the month's characters
  run out. Live from the 2026-10-22 posts on. The owner's message took about
  22 h to reach the session, so both 10-21 posts were Steffan.
- **2026-10-21 — ELEVENLABS: "All of that, plus sound effects."** In the HQ
  the owner chose everything on the shortlist: (1) a listen-check on every
  video (ElevenLabs transcribes the narration before upload and blocks a
  garbled read), (2) the owner's own cloned voice as a backup in case Brian's
  creator withdraws that library voice, and (3) royalty-free ElevenLabs sound
  effects for the edits. Their music (17 min/month on Starter, no Content ID
  clause) and dubbing (no automatic route to Shorts) stay out.
- **2026-10-22 — SOUND EFFECTS: all four, rotating.** In the HQ the owner
  watched a test edit (stone slam on the first frame, blade whoosh into the
  quote) and a sampler of all four ElevenLabs sounds, and picked "Use all
  four, rotating". All four are approved in data/sfx.json and every edit gets
  one impact and one whoosh, a different pair each day (REEL_EDIT_SFX=1).
  Same day: the 15:00 UTC post was lost because `apt-get` hung on a stalled
  mirror for the whole 60-minute job; the install step is now time-boxed and
  retried (15-minute ceiling), and the missed post was re-run by hand.
- **2026-10-22 — BACKUP VOICE: not now.** Asked in the HQ to record a cloned
  voice of their own as Brian's backup, the owner chose "Not now".
  `ELEVENLABS_BACKUP_VOICE_ID` stays empty and Steffan stays the fallback. The
  code path is built and tested, so turning it on later is one id in
  daily-short.yml.
- **2026-10-23 — "GET THEM WORKING": every bot has a standing job.** Owner,
  in the HQ: *"Why is everybody on call? Get them working"*. Nothing was
  broken (the bots' only standing job was 2 posts a day, done by 15:33 UTC),
  but the idle lineup hid a real risk nobody watched: 36 unused edit quotes
  (18 days at 2 a day), 1 story left, and a generated fallback that needs the
  missing API credit, so the channel would have gone quiet around 2026-11-10.
  On 10-21 the owner skipped the offered agent jobs; asked now to get the
  team working, these became standing jobs:
  * **Varro, the Librarian** (scheduled task `trig_0131CeoTYCTKpM5pQx4adBsn`,
    Mondays 13:07 UTC, fires into the chief session) keeps the quote shelf at
    30+ days via `scripts/shelf.py` (every quote verbatim and correctly cited,
    never aired, written like the recent winners). The HQ warns under 14 days.
  * **Apelles** rehearses the next post twice a day (edit-preview 08:40 and
    19:40 UTC, DRY_RUN, rendered for its air day) and the HQ plays it under
    Next on air before it airs. ~2 extra Brian reads a day (well inside the
    40k-character Starter plan).
  * The HQ shows finished shifts as "Done for today" and work waiting on the
    owner as "Needs you": Orpheus's 9 original songs from Oct 12 went into the
    HQ as a pick (asks/music). Nothing new airs until the owner chooses.
  * Done 2026-10-25 (the restock paused 10-23 to 10-25 on a usage limit):
    +80 quotes, 112 fresh = 56 days, to 2026-12-20, balanced across the three
    authors. Apelles now also rehearses right after every Producer run
    (GitHub fired his crons 2-5 hours late), and a rehearsal plays only
    approved sounds (the first one after the slash was removed still played
    it). The citation checker read Enchiridion 29/42 and Discourses I.5 as
    the section before; fixed, and every shelved and aired citation audited
    correct.
- **2026-10-25 — SOUND EFFECTS: the slash is out.** Owner, in the HQ:
  *"Remove the slash sound effect it sucks"*. The blade-swing whoosh
  (`whoosh_blade`) is unapproved in data/sfx.json; the stone slam, the boom
  and the air whoosh stay, so every edit now opens on one of the two impacts
  and whooshes into the quote with the air whoosh. Supersedes the 10-22 "all
  four, rotating" for that one sound.
- **2026-10-25 — EDIT MUSIC: songs 1 and 9 air for now; find much better
  music.** Owner, in the HQ, about the 9 original ACE-Step songs from
  Oct 12: *"All these still kinda suck, but I think the first one and the
  last one are the best for now but we really do need to find much better
  music so have an agent work on it"*. Approved `bass_motivation__xl` (#1,
  piano + bass drops) and `promise_spedup__xl` (#9, bright sped-up), which
  replace the Kevin MacLeod fallback and alternate (playlist shuffle) from
  the 2026-10-26 posts. The other seven stay unapproved. Orpheus (Composer)
  gets the standing job of finding much better music the channel can own
  or license for monetized Shorts; the owner judges every candidate by ear
  in the HQ, and nothing new airs until he picks it.
- **2026-10-27 — SOUND EFFECTS: no whoosh at all.** Owner, in the HQ:
  *"Remove the swoosh sound effect it sucks"* (two days after the slash).
  `whoosh_air` is unapproved too, so no whoosh airs; every edit still opens on
  one of the two impacts (boom or stone slam), rotating by day. Supersedes the
  10-22 "all four" and the 10-25 "the air whoosh stays".
- **2026-10-27 — STRATEGIST: Agrippa fired, Frontinus hired for free.**
  Owner, in the HQ: *"I want to fire our strategist find some who will do this
  for free before we fire though"*. Agrippa (scripts/strategy_loop.py) sent
  the numbers to Claude Opus through the paid API; the credit ran out before
  his first real run, data/strategy.md was still the empty template, and he
  failed every day. Frontinus (scripts/strategist.py) does the job with plain
  statistics from data the bots already keep, so it costs nothing: edits
  compared at day 3, each against the edits aired the same week (reach grew
  5-10x mid-October, which raw views would blame on early October's ten Marcus
  edits), plus retention; 3+ settled edits before a verdict. Unlike Agrippa,
  his read steers what airs: data/strategy.json's theme_rank makes the edit
  picker play winning themes first within the author rotation (first read:
  discipline and resilience win; control and time lose; command-style hooks
  2.5x). strategy-update.yml now runs him with no secrets. Hired first,
  verified, then the paid strategist was retired, as asked.
- **2026-10-27 — EDIT MUSIC: ElevenLabs 1 and 2 replace songs 1 and 9.**
  Owner, in the HQ, judging Orpheus's 10 ElevenLabs tracks: *"1 and 2 are
  good, 3 and 4 are not, 5 is too loud, 6 is bad, 7 is too hype music, 8 is
  alright a bit inspiring, 9 is way too much energy for our channel. Keep
  working on getting better music but for now 1 and 2 pass for something
  better than we had before."* Approved `el_bass_piano` (piano ostinato +
  massive bass drop) and `el_bass_felt_dark` (dark felt piano + braams);
  the ACE-Step songs 1 and 9 are retired from the rotation (unapproved, kept
  in the bank). The channel's sound, from his ear: dark, piano-led,
  cinematic, restrained energy; not bright, not organ, not hype, not loud.
  Orpheus keeps working toward it.
- **2026-10-27 — EDIT MUSIC: all nine round-3 tracks join the rotation.**
  Owner, in the HQ, on the round-3 sampler (nine tracks built from his two
  picks: dark, piano-led, restrained): *"All are good rotate them"*. Approved
  every `el3_*` track (felt piano + cello, grand piano + braams, heartbeat
  pulse, distant taiko, warm upright piano, wordless choir + braams, low string
  ostinato, minimal piano + sub, more like new 1), so 11 tracks shuffle: each
  airs once per cycle (about 5.5 days at 2 posts a day), never twice in a row.
  Orpheus's search for "much better music" is answered: no new round is made
  unless the owner asks for one (ElevenLabs credit stays with Brian). Two
  fixes ride along: a cut that would run out before the Short ends starts
  early enough to end with the track (the upright piano drops 24 s into 40 s;
  the bed loops, so it used to restart at the drop in the last second), and
  Apelles re-rehearses when the next Short's planned music or sounds change,
  not only when its quote does.
- **2026-10-28 — INSTAGRAM: Echo runs it.** Owner, in the HQ: *"lets work on
  the instagram account now what do we still have to complete for setup and
  get people to run that aswell"*. Where it stood: the cross-post had never
  once worked since June. The key in GitHub was pasted across several lines
  (Meta: "Cannot parse access token"), nothing refreshed a key that lasts 60
  days, and every failure was hidden inside the Producer's logs, whose "e"s and
  "d"s the broken secret blanked out.
  Built: **Echo**, a crew member with his own job (`instagram.yml`,
  `scripts/echo.py`). After every Producer run he posts the new Short to
  Instagram as a Reel from the Producer's hand-over (the `posted-short`
  artifact: the video and an Instagram caption with at most 5 hashtags, no
  `#shorts`, the CC BY credit when one is owed). He keeps the key alive by
  refreshing it weekly (`src/ig_key.py`; a changed key is kept encrypted with
  the owner's own key in the `echo-key` release, never in git). He also brings
  followers and Reel views into the HQ: the lineup and the Channel view's
  Instagram block. The Producer no longer reads any Instagram secret, so its
  logs are readable again. Key path: Instagram Login, made in Meta's App
  Dashboard (Instagram > API setup with Instagram login > Generate token), so
  no Facebook Page, app review or `IG_USER_ID` is needed.
  **Owner's part** (HQ ask `instagram-key`): make the Instagram account public
  and professional, create the Meta app, generate the key, and paste it into
  `IG_ACCESS_TOKEN` as ONE line. Echo's first shift after that posts the
  latest Short. Not touched: the 59 dead MP4s (12.2 GB) left in the
  `media-bucket` release by the old cross-post. Deleting them is the owner's
  call (2026-08-23).
- **2026-11-01 — PROMO: the journal costs $5.99, and descriptions use the
  owner's own line.** Owner, in the HQ: *"I made Try our 30-Day Guided
  Journal ONLY $5.99 - https://soicism.gumroad.com/l/cslosv"*. Gumroad lists
  The Stoic Reset at C$5.99 (US$4.29). All three description CTAs said "free",
  and the backup bank still carried "FREE this month only" and "free, but only
  for June". From the next upload on, every description ends with his line,
  verbatim, and a backup airs with the current line instead of the one it was
  rendered with (`promo.refresh`). 276 published descriptions (2026-06-16 to
  11-01) still say free: the owner decides whether to rewrite them (HQ ask
  `old-descriptions`). Not "link in bio" on Instagram yet: captions can't hold
  a tappable link, and whether his bio carries it is asked too.
- **2026-11-02 — The older descriptions stay as they are.** Owner, in the HQ,
  on the 276 Shorts (2026-06-16 to 11-01) whose descriptions still call the
  journal free: *"Leave them"*. Nothing published gets rewritten; only new
  Shorts carry his $5.99 line (first live: 2026-11-01, youtu.be/_jeE4iqaJbc).
  Don't propose a bulk rewrite again unless he asks.
- **2026-11-02 — INSTAGRAM: on hold ("Not now").** Owner, in the HQ, on the
  Instagram key steps (he had got stuck at Meta's developer sign-up): *"Not
  now"*. YouTube posting is unchanged. Echo keeps his shifts but shows **on
  hold** in the HQ instead of failed, because only the owner can fix a missing
  or refused key (`ownerAction` in `data/ig_status.json`). He stops committing
  a status whose only change is the check time: a key that stayed broken
  had made 27 commits from 10-29 to 11-02. The day a working key lands in
  `IG_ACCESS_TOKEN`, his next shift posts the latest Short with no other step.
  The bio-link question is withdrawn until then. The steps stay in the HQ ask
  `instagram-key` for whenever he picks it up again.
- **2026-11-03 — PRIORITY: the channel and its growth.** Owner: *"Focus on
  the channel and growth instagram is still up in the air for now"*. Work goes
  to the YouTube channel's growth (views per day, subscribers, the 500 subs +
  3M views/90d goal). Instagram stays on hold, as on 11-02, until he raises
  it. First read: about 400 views a day from 2 Shorts (median ~200 each, nearly
  all in a Short's first day), +1-4 subscribers a day, 252 subscribers. No video
  trait (watch %, length, quote or hook length, looping) predicts reach across
  32 edits. The upload hour does: across all 294 Shorts, each against its own
  week, 00-03 UTC posts get 1.15x, 04-11 UTC 1.0x, 12-19 UTC 0.75x. Since
  October the 15:00-UTC second post averages 0.60x, and all five weakest edits
  were posted in that slot.
- **2026-11-03 — MARKETING: Cicero hired.** Owner, in the HQ: *"Hire a
  marketing professional"*. Cicero (`scripts/marketer.py`, daily, free) works
  on how the channel reaches people, where Frontinus reads what the content
  does. Every day: the funnel (views and subscribers a day, this week against
  last), reach by upload hour, and his tests. He tests one change at a time,
  each with a question, a measure and a verdict, and ships none without the
  owner's yes in the HQ. His first test is the waiting `post-times` ask (the
  second Short in the morning). It is judged by the second Short's day-1 views
  over the same day's first, 0.63x before (median of 15 days). Queued after it:
  the pinned comment (every edit asks "Which line hit hardest?" under a one-line
  quote, and no viewer has ever answered), a playlist per philosopher, and, if
  mornings work, a third Short (that one is the owner's cadence call).
- **2026-11-06 — POSTING TIME: the second Short moves to the morning.** Owner,
  in the HQ, on Cicero's first test: *"Yes, move it"*. `POST_SLOT_HOURS`
  0,15 -> 0,7 and `MIN_GAP_HOURS` 6 -> 5: the second Short now comes from the
  07:00 UTC run (GitHub starts it around 08:00-10:30, about 3-5 AM Toronto)
  instead of 15:00 (about 11 AM-1 PM). Still 2 a day, and the evening Short is
  unchanged. Cicero judges it from 11-06 to 11-20 by the second Short's day-1
  views over the same day's first, against the 0.63x median before (15 days),
  then reports a verdict: win at 1.2x or better, loss at 0.85x or worse.
- **2026-11-06 — "Get everyone working harder."** Owner, in the HQ. The
  content crew already works every day: Producer 2 Shorts, Apelles rehearses
  each, Frontinus and Cicero read daily, Varro restocks weekly (48 days on the
  shelf). Instagram is still on hold by his choice, and Orpheus makes music only
  on request. So the extra effort went where growth is:
  * **Cicero** proposes his next two tests now, each built and gated on the
    ledger, so nothing changes until the owner says yes. Test 2: a real
    question under each Short, matched to the quote's theme (no viewer has ever
    answered "Which line hit hardest?"), alternating days, judged by viewer
    comments per 1,000 views. Test 3: a playlist per philosopher, judged by the
    share of views from playlists. The third Short a day waits for the slot test
    to end (11-20), because it would muddle that test.
  * **Glaux** now also pulls who watches (countries, traffic sources,
    subscribed or not) every day, so Cicero's timing calls rest on where
    viewers are, not only on upload hours.
- **2026-11-06 — DESCRIPTIONS: the owner's viral style on every Short.**
  Owner, in the HQ, on Cicero's test 2 card ("a real question under each
  Short?"): *"This is a viral description from a short not from our channel
  that did well use it as inspiration for pur next shorts: Real power doesn't
  come from being the strongest, fastest, or smartest. ... 💬 Question: What
  matters more in life — talent or determination? Share your thoughts in the"*
  (the full example is in doctrine 10). Read as his yes to test 2 AND the style
  for every Short from now on: no A/B, he asked for it on "our next shorts".
  Done the same day:
  * Each of the 90 quotes still to air has its own three short paragraphs and
    one question (`data/edit_quotes.json`). `scripts/shelf.py` refuses a new
    quote without them, so Varro writes them with every restock.
  * The description is now: paragraphs, "💬 Question: <question> Share your
    thoughts in the comments.", the quote word for word with its source, the
    hashtags, the journal line. The same question is the channel's comment
    under the Short, replacing "Which line hit hardest? Write it below." Echo's
    Instagram caption carries the same words once Instagram resumes.
  * Cicero's test 2 now judges it before/after: viewer comments per 1,000 views
    on new-style Shorts, 11-06 to 11-20, against the 14 days before (5 viewer
    comments on 28 edits, 0.87 per 1,000 views; 5 on all 51 edits since 10-02).
  * The HQ's Next on air card shows the next Short's description and question,
    so the owner can read them before they air and veto any.
- **2026-11-06 — PLAYLISTS: one per philosopher.** Owner, in the HQ, on
  Cicero's test 3: *"Yes, make the playlists"* (00:22 UTC; the message reached
  the chief session 20 minutes late, after it had told him the test still
  waited). Three public playlists, "Marcus Aurelius quotes: Stoic Shorts" and
  the same for Seneca and Epictetus, made by the first daily-short run after
  the change; every public edit filed newest first, older ones backfilled up to
  40 a run, each new Short added the day it airs. Shorts the prune bot unlists
  are kept out and taken out again, so the playlists don't bring back what
  pruning hid. Cicero judges it by the share of views from playlists, 11-06 to
  11-20 against the 14 days before (0% before).
- **2026-11-07 — A GOAL FOR 2027 (asked, waiting for his pick).** Owner, in
  the HQ: *"Brainstorm some goal for this channel for the new year i want to
  makr something we can work towards instead if aimlessly trying things"*.
  Where the channel stands (2026-11-06): 257 subscribers (+1.0 to 1.5 a day),
  about 380 views a day over four weeks (475 the last week), best Short ever
  1,255 views, new-style edits a median of 178, 98% of views from people who
  don't subscribe. YouTube's first payout tier (500 subscribers + 3M Shorts
  views in 90 days) needs about 33,000 views a day, 70x today, which is why
  the old goal bar sat under 1%. Four options went to `asks/goal-2027`:
  1. **A million views and 1,000 subscribers in 2027** (Claude's pick: about
     2,700 views a day on average, 6x today; checkpoints 100k / 300k / 600k
     views by Mar 31 / Jun 30 / Sep 30). October showed the jump is possible:
     the edits took the channel from about 20 views a day to 475 in four weeks.
  2. Monetized in 2027 (the payout tier by Dec 31: a moonshot, 70x).
  3. A Short past 100,000 views by Mar 31 (one breakout first).
  4. 1,000 subscribers by the end of 2027 (the safe one).
  Built before his pick so it is live the moment he taps it: `data/goals.json`,
  `scripts/goals.py` (pace now vs pace needed, quarterly checkpoints), the HQ's
  goal card on the Now tab, and Cicero's read opens with it. When he picks,
  set `chosen` in `data/goals.json` and log the decision here.
- **2026-11-07 — THE GOAL FOR 2027: a million views and 1,000 subscribers.**
  Owner, in the HQ, on `asks/goal-2027`: *"A million views and 1,000
  subscribers in 2027"* (Claude's pick of the four). `data/goals.json`
  `chosen: "million"`. What it takes: about 2,740 views a day on average
  through 2027 (the channel did about 407 over the four weeks to 11-07) and
  about 1.8 new subscribers a day (1.2 then). Checkpoints, each judged on its
  date: 100,000 views and 450 subscribers by Mar 31; 300,000 and 600 by
  Jun 30; 600,000 and 800 by Sep 30; 1,000,000 and 1,000 by Dec 31. The HQ's
  goal card shows the pace against what's needed; Cicero's read opens with it
  and every test is judged by whether it moves these numbers; Varro restocks
  with quotes like the ones that bring the most views. Views count from
  Jan 1, 2027; November and December are the run-up. This replaces "500
  subs + 3M Shorts views in 90 days" as the working goal (that payout tier
  is the step after).
- **2026-11-07 — WHAT OUR AUDIENCE SEARCHES FOR (researched; how to use it
  waits for his yes).** Owner, in the HQ: *"do some research on things that
  our audience actually care about and would watch in our niche. give me a list
  of 10 things people might potentially search for. we will use it make our
  shorts easier to find"*. Researched from YouTube's own search suggestions
  (about 160 starting phrases), the searches that already found us (Glaux now
  pulls them: `data/audience.json` searchTerms) and the audience profile. The
  finding: search brought 225 views since June, all from broad words
  (stoicism 52, stoic 18, marcus aurelius 16), none from problem searches,
  which are searched far more. The ten (`data/search_phrases.json`,
  `data/search_research.md`): how to stop overthinking, how to control your
  emotions, how to not care what others think, how to stay calm under
  pressure, how to stay disciplined, how to stop procrastinating, how to get
  through hard times, how to deal with toxic people, how to be happy with
  less, marcus aurelius quotes. Left out on purpose (doctrine 5): the
  manosphere corner (women, manipulation, narcissists). How to use them is
  Cicero's test 4 (`search-phrases`, HQ `asks/search-phrases`): built and
  off until he says yes.
- **2026-11-07 — SEARCHES ON: descriptions, hashtags and tags (not titles).**
  Owner, in the HQ, on `asks/search-phrases`: *"Yes: descriptions, hashtags
  and tags"*. From the first Short of 11-08, each edit's description opens with
  the search its quote answers ("How to control your emotions: Marcus
  Aurelius's answer."), its topic hashtag follows #stoicism, and the search
  and "<author> quotes" lead its tags. Titles stay as they are. Cicero's test 4
  (`search-phrases`, running from 11-08) judges it by the share of views from
  YouTube search, 14 days against the 14 before (about 4% now).
- **2026-11-07 — "use this advice to grow our youtube channel": evidence before
  we make a Short.** Owner, in the HQ, pasting the first 2:36 of Jake Trinder's
  talk on growing channels (the paste stops mid-sentence). Its plan: ideas the
  audience is proven to want ("Knowing your audience matters, but it does not
  prove that they will choose the subject on YouTube. So, you need evidence
  that they will actually watch these videos before you even press record"),
  packaging that beats the competition, videos good enough to sell, and
  winner after winner from data. Applied:
  * Evidence: the scout (`scripts/scout.py`, daily in Glaux's job, free):
    this month's Stoicism Shorts on other channels that reached far past their
    own subscribers, by our themes and philosophers, with the titles that won.
    Varro now reads it before every restock: write on the topics the niche
    proves, packaged like its winners.
  * Evidence from search: the 10 searches (on from 11-08) and the searches
    that already find us (Glaux's daily pull).
  * Winner after winner from data: Frontinus (our own winners order the
    shelf), Cicero (tests judged against the 2027 goal).
  If the owner pastes the rest of the talk, apply its packaging and data steps
  the same way.
- **2026-11-07 — INSTAGRAM THROUGH BUFFER (not Meta's developer site).**
  Owner, in chat: *"how can i connect this to insagram withoiut goign though
  meta developers?"*, then a screenshot of Meta's developer sign-up stuck on the
  text code that never arrives (a known Meta problem in 2026), then *"
  BUFFER_API_KEY is added"*. Echo now posts each new Short as a Reel through
  Buffer (`src/buffer_ig.py`), which Meta has approved: the owner connected the
  channel's Instagram inside Buffer, no developer account. Buffer's free plan
  covers it (3 channels, 1 API key). The Meta path (`IG_ACCESS_TOKEN`) stays as
  the fallback when `BUFFER_API_KEY` is not set. Instagram's own numbers
  (followers, views) aren't pulled through Buffer; each Reel's link is.
- **2026-11-10 — INSTAGRAM BIO.** Owner, in the HQ: *"Write a bio for the
  instagram"*. No app can change an Instagram bio (neither Buffer nor Meta's
  API), so it is written for him to paste, with a Copy button per field in the
  HQ ask `instagram-bio` (asks can now carry `copy: [{label, text}]`). Kept in
  `data/instagram_profile.json`:
  * Name: "Forged in Stoicism | Stoic Quotes" (the name is the part of a
    profile Instagram search reads, besides the handle).
  * Bio (142 of 150 characters): "One Stoic lesson a day. Strength for the
    hard weeks. / Real quotes from Marcus Aurelius, Seneca & Epictetus. /
    👇 The Stoic Reset, a 30-day journal". What a visitor gets, for the hard
    weeks (doctrine 5: widen the door); why to trust it (every quote verbatim
    from the source, rare in this niche); the product.
  * Links: the journal first (it shows under the bio), then YouTube
    (youtube.com/@forged.in.stoicism).
  His pick decides whether every Reel's caption also says "The Stoic Reset, a
  30-day guided journal: link in bio." It airs only when the bio is on the
  profile AND he said yes (`onProfile`, `reelsPointToBio`): a "link in bio"
  line with no link there would send people nowhere.
- **2026-11-10 — VIDEO QUALITY: A CREW REDESIGNS THE VIDEOS (nothing live
  until the owner picks).** Owner, in the HQ: *"Deploy agents to design higher
  quality videos"*. The audit (the next Short frame by frame against this
  month's top Stoicism Shorts, data/scout.md): theirs are full colour,
  painterly scenes of Roman figures living the line, premium type with gold key
  words; ours were washed-out black-and-white stock (a toaster under "Angry
  about it?"), the hook drawn at 40% opacity on frame 0 (grey on grey, where
  the swipe is decided), a letterboxed stock clip, an empty ending, and sound at
  -17.3 LUFS (YouTube plays at -14 and never turns a quiet Short up). Built,
  all behind switches that are OFF on the live channel:
  * Zeuxis, the painter (`src/painter.py`, `REEL_PICTURE=painted`): every shot
    a free FLUX.2 [klein] still on Cloudflare (~208 neurons each, inside the
    free 10k/day), a recurring cast ({man}, {marcus}, {seneca}, {epictetus}:
    fixed look + seed; the first real renders kept one face across all shots),
    per-shot exposure, a warm grade, sub-pixel motion (measured: no judder; the
    owner's 2026-10-01 "no shaking" rule), bars found and cropped.
  * Plutarch, the scene writer: 7 shots for each of the next 12 quotes
    (`scenes`, docs/scene_writing.md, validated by `shelf.scene_problems`).
  * Callimachus, the typographer (`src/edit_type.py`, `REEL_TYPE=v2`): Anton
    hook readable on frame 0, Cormorant Garamond quote with gold italics,
    Cinzel author + source, the @handle, text held to the last frame. Gold
    words live only in `data/edit_type.json` (the scene writer's duplicate
    fields were folded into it: one source).
  * Loudness mastering to -14 LUFS (`src/master.py`, `REEL_MASTER_LUFS`).
  * The design lab (`design-lab.yml`, `scripts/design_lab.py`): one quote in
    each look, DRY_RUN, for the owner's side-by-side pick.
  `REEL_EDIT_LOOK=painted` turns the whole look on (daily_post `_paint_edit`,
  `_type_edit`). The 5-hour Claude usage limit stopped three agents at once on
  11-10 23:10 UTC (reset 00:40): run at most two crew agents together, prefer
  Sonnet for writing jobs, downscale frames before reading them.
- **2026-11-11 — INSTAGRAM BIO IS UP; EVERY REEL POINTS TO IT.** Owner, in
  the HQ, on the bio card: *"Done, and point every Reel to it"*. His profile
  carries the name, bio and links from `data/instagram_profile.json`
  (`onProfile` true), and every Reel's caption now ends its follow line with
  "The Stoic Reset, a 30-day guided journal: link in bio." (`reelsPointToBio`
  true; `publish_instagram.points_to_bio`). The caption is built when the
  Short renders, so it starts with the next posting run.
- **2026-11-11 — THE NEW LOOK IS LIVE.** Owner, in the HQ (asks/new-look),
  after watching two Shorts each played as today's look then the new one:
  *"Switch to the new look"*. `REEL_EDIT_LOOK: "painted"` in daily-short.yml
  and edit-preview.yml (the rehearsal under Next on air is exactly what airs):
  colour paintings of every shot (free FLUX.2 [klein]; the quote's `scenes`,
  else a template from its stock keywords), the v2 type with gold words, sound
  mastered to -14 LUFS. First live post: the 2026-11-12 03:00 UTC run
  (fly_from_the_stronger). Before he saw it, every frame of the lab renders
  was checked and the weak ones were repainted: the painter keeps people-words
  out of empty shots (a boulder grew hands), lamp light is light rather than a
  lamp object (a lamp took a wine cup's place), and docs/scene_writing.md rule
  6 has the wording lessons. Varro now writes `scenes` and gold words for every
  new quote; the rest of the shelf gets scenes from Plutarch. `""` brings the
  old look back; changing the look again needs his say-so (a test guards it).
- **2026-11-11 — "THE IMAGES SOMETIMES LOOK OFF": THE CREW KEEPS IMPROVING
  THEM.** Owner, in the HQ, right after switching: *"New look is better but
  the generated images sometimes look off continuously improve the shorts
  utilizing the agents specific tasks"*. Built:
  * Longinus in the pipeline (`src/inspector.py`): every painted shot is
    judged by a free vision model before it airs, and a flagged shot is
    repainted with a new seed (up to 2 times); the verdicts are cached with
    the still so the live post repeats the rehearsal.
  * Longinus's review (scheduled, 04:41 and 08:41 UTC): looks at the next
    Short's rehearsal by eye and rewrites any shot that still looks off,
    then re-rehearses it. His fixes go in `data/longinus.csv`.
  * The weekly crew review (scheduled, Thursdays 20:23 UTC): Zeuxis
    (picture), Plutarch (scenes), Callimachus (type) each make one
    improvement from the week's evidence (`data/inspector.csv`,
    `data/longinus.csv`, Cicero's numbers).
  * Cicero's test 5, `new-look`: the median edit's views at 3 days, the 14
    days from 2026-11-12 against the 14 before (median 241).
  Rule: defect fixes ship directly; anything that changes the LOOK itself
  (fonts, colours, layout, motion style, music) goes to the owner first as
  an HQ card with a before/after video.
  Found and fixed the same day: the lab had used up Cloudflare's free 10,000
  neurons, the first new-look rehearsal fell back to stock, and the
  frame-fill check read a dark stock clip as bars on all five attempts (it
  would have blocked a live post the same way). Only a painted slot can
  fail that check now. The lab never runs before the day's posts have
  painted (it shares the free allowance).
- **2026-11-11 — AUTONOMY: THE CREW WORKS ON ITS OWN; THE OWNER REVIEWS THE
  WORK.** Owner, in chat: *"improve the stoics channel by getting agents to do
  their work autonomously, an dbarinstorm more ideas so i can review the
  work."* The rule from here on:
  * A change that is reversible and touches only WORDS and TIMING
    (descriptions, titles, tags, hashtags, the comment under a Short, the
    posting time inside the owner's two-a-day cadence, playlists, replies to
    viewers) may start without asking. It appears on the HQ's Ideas board as a
    running card the owner can stop, with its numbers as they come in.
  * Anything that changes the LOOK (type, colours, layout, motion), the voice,
    the music, the number of posts a day, the product or its price, or that
    costs money, is proposed as an open idea card and waits for his Go.
  * Defect fixes ship directly (the 11-11 rule stands).
  Built: the Ideas board (`asks/*` with `kind: "idea"`, Go / Not now / Stop,
  running cards with outcomes; `hq/forged-hq.html` drawIdeas), nine ideas
  ranked by expected effect on the 2027 goal (TikTok through Buffer, a third
  Short a day, a weekly compilation video, a follow line, channel name and
  About for search, the search in titles, an on-video follow line, a Spanish
  twin channel later, Gumroad sales in the HQ), and three running (replies
  back on a free model, question hooks in Varro's rules, the wallpaper packs
  the owner asked for on 11-12). Cicero's shift (scheduled,
  `trig_01JAMtZAfVzZxRCADuaCBNjU`, Fridays 10:53 UTC) judges finished tests,
  starts queued ones within the rule, proposes at most one new idea a week.
- **2026-11-12 — REPLIES ON A FREE MODEL; THE PAID KEY'S REFUSALS NO LONGER
  REPEAT.** Comment replies had been off since the Anthropic credit emptied
  (the 11-12 01:11 run printed the "credit balance is too low" refusal four
  times and replied to nobody). `src/llm.py` now has a second provider,
  Cloudflare Workers AI's Llama 3.3 70B (free, inside the 10,000 neurons a day
  the paintings share; under 1% of it for a day's replies), allowed ONLY for
  `FREE_OK` features (replies): the generator and the reviewer stay
  paid-key-only, because no model is trusted to write a verbatim quote. The
  first credit refusal in a run marks Anthropic down for the rest of it. Test
  6, `follow-line` (kind `subs_per_1k`), is queued to start 2026-11-21 under
  the autonomy rule; Varro writes two of three new hooks as questions while
  Frontinus's read says questions win (1.49x).
- **2026-11-12 — THE FIRST NEW-LOOK SHORT AIRED (youtube.com/shorts/Pp3mrJFcdeg,
  01:13 UTC).** Every shot painted; the inspector flagged a glass cup in shot 2
  and had it repainted before it aired; -14.2 LUFS; the Reel followed with the
  link-in-bio line. Two slips found in its log and fixed: the v2 poster did
  not render (the opening clip is ~1.3 s and the poster sought to 1.5 s; it
  now seeks inside the clip) and `variety_check` warned every run that the
  format and the voice don't vary (they are the owner's standing choices, now
  exempt).

## 2026-11-13: Token diet (owner, chat: "We keep reaching the limit too quickly please create skills or find ways to reduce token usage")

The limit is the Claude plan's usage window, spent by context size times turns. In force from today:
- CLAUDE.md is short (8 KB, was 53 KB). The reference moved to docs/reference.md; every session reads one section at a time, never a whole file.
- The crew's shifts are skills (.claude/skills: longinus-review, crew-review, cicero-shift, varro-restock, hq-inbox, hq-protocol), each run by its scheduled task in a SMALL standing session on Sonnet (one per crew member, ids in the HQ's hq/config), never in the chief chat. The old tasks that fired into the chief chat are disabled, never deleted (deleting a task deletes the sessions it started). The HQ sync runs on Sonnet too.
- The owner's HQ messages keep waking the chief chat (the page's "send to Claude" reaches the session that published it; a separate inbox session was tried the same day and retired: a fired message started a session without the repo, and the small sessions have no HQ database tools). The chief answers short, hands building to one Sonnet agent. The small crew sessions report into the HQ through git: `scripts/hq_outbox.py` lines (log, ask outcomes, new idea cards) that the HQ sync folds into hq/studio and the page merges.
- Every session works small: batched shell work, one small frame sheet at most and only when something is flagged, one helper agent at a time on Sonnet, no design-lab runs or re-rehearsals unless needed, one short report.
- Owner's call, still open: disconnect the connectors this project never uses (ElevenLabs, Figma, Higgsfield, Era Context, Canva, Picsart, Shopify, Jotform, LlamaParse, Gmail, Calendar, Drive, Sheets, Spotify, Microsoft Learn, the Economic Index): their ~900 tool names ride along in every turn of the chief chat. The Monday "Stoic Bots weekly episode" task (six agents a week) is the account's other big draw.

## 2026-11-13: Wallpaper packs (owner 2026-11-12, chat: "create some Desktop & Mobile Wallpaper Packs I can sell on gumbee aswell for the channel")

Built as scripts/wallpapers.py + wallpapers.yml (dispatch only): one pack (an author) in one size (phone 1170x2532 or desktop 3840x2160) per run, painted by the channel's painter from the quotes' scenes with the v2 type over a soft band, zipped with a cover and README into the `wallpapers` release. Painting shares Cloudflare's free allowance with the posts, so a pack paints only after 20:00 UTC (about 2,100 neurons a phone pack, 3,100 desktop). Listing copy and prices (C$4.99 a pack, C$9.99 the bundle of three) in docs/wallpapers.md. A product and its price wait for the owner's Go (autonomy rule): nothing is listed on Gumroad until he says so.

## 2026-11-13: A third Short a day (owner, HQ idea card: "A third Short a day, in the evening: Go")

- daily-short.yml: `MAX_POSTS_PER_DAY` 3, `POST_SLOT_HOURS` "0,7,19" (the third post waits for 19:00 UTC; the 19:00 and 23:00 crons post it), `ELEVENLABS_POSTS_PER_DAY` 5. Reverses his Oct 18 choice of two over three, on the goal's arithmetic (about 2,740 views a day needed; about 1,200 from two).
- Watch: ElevenLabs (about 6 Brian reads a day with the rehearsals, about 24k of 40k characters a month); Cloudflare's free painting (three rehearsals about 6,600 neurons, the nightly wallpaper pack 2,100: the pack paints only what is left and retries the next night); the shelf drains 1.5x faster (about 27 days now; Varro restocks Mondays).
- Cicero's test `third-short` judges it after 14 days by views a day and views per Short. A loss (fewer views a day, or each Short starved) goes back to the owner as an ask; never a silent revert of his cadence call.

## 2026-11-16: Red for the important words; no ask to comment (owner, chat, with a screenshot of a Reel)

- "There a little red line that catches your eye on all the new shorts remove it." A thin red strip at the right edge of every painted Short (it is in every painted render since 2026-11-10 and never in the old stock look; no colour in the code is red: a rendering fault, traced with scripts/edge_probe.py, fixed in the painted chain).
- "It also gave me an idea to use red to highlight the important speaking points do that." The hook's punch word and the quote's key phrases (data/edit_type.json) are red (edit_type.RED, EF3B2D) instead of gold; the spoken hook word still lights gold; the author and the rule stay gold. REEL_EMPHASIS_COLOUR sets another colour.
- "make the shorts a bit less boring and more enticing to leave a comment but dont ask to leave a comment." The description and the Instagram caption keep the question and drop "Share your thoughts in the comments."; the Shorts never ask. Comments are to come from what the Short says (a stance, a choice, today's world), not from a request.

## 2026-11-16: Today's world (owner, chat)

Owner: "Also try to make the shorts a bit less boring and more enticing to leave a comment but dont ask to leave a comment. Pivot the shorts to somethign more relevant to todays world and news everyday or find a way to figure out whats trending the day of before posting and post relating to that event".

- Fama (`scripts/fama.py`, doctrine 11) reads today's US trends (Google Trends, Wikipedia most-read, Google News) before each Short is rehearsed, once per post, and writes `data/topical.json`.
- When a safe trend fits one of the next 12 quotes, that quote airs with a topical hook (one highlighted word), a description lead, a question and tags; the hook invites an answer and never asks for comments.
- A plain-code screen drops tragedy, harm, politics, religion and anything about a minor before a model sees a word; names and numbers must come from the trend itself; any failed check means the Short airs as usual.
- The quote itself never changes: verbatim, same citation. Cicero's test `topical` measures it.

## 2026-11-19: Shorts from the owner's own thoughts (owner, HQ)

Owner: "I want to make the short more personal and based on my life: Heres some of my recent thoughts have them correlate to the message and a stoic teaching." His five thoughts, verbatim:
1. "Life is going to be hard the longer you keep it easy and easy once you learn to live through hard things."
2. "When you have trouble focusing you probably are living with too much noise you have to find a way to block it out and focus on whats important today not tomorrow just today"
3. "You have so little time in this world do not waste your energy on things that you know will not impact poepl around you for the better"
4. "Focus on the high impact things the good things the things that make people happy for the future"
5. "Certainty is absurd and always be kind to others you never know they might repay the favour"

- Five shelf entries marked `"personal": true` (the last five in `data/edit_quotes.json`), one per thought, each paired with the Stoic text that says the same: Seneca Letter 18 (1), Seneca Letter 55 (2), Marcus Aurelius 12.20 (3), Seneca Letter 8 (4), Epictetus Discourses IV.13 (5). The hook is his thought condensed in his own words; the description's first paragraph is his thought with spelling and punctuation cleaned; his words are never attributed to a philosopher.
- They air FIRST, one at a time in shelf order, ahead of Fama's topical plan and the author rotation (`edits.personal_fresh`, `edits.pick`; test in `tests/test_edits.py`). `scripts/shelf.py` allows the optional `personal` key between `visuals` and `scenes`.
- Going forward, when the owner sends a new thought of his own, Varro makes it a `personal` entry the same way.

## 2026-11-22: Cicero first (owner, in the HQ, about Cicero's card: "prioritize this one")

Cicero's shift (growth: the funnel, the running tests, the next test) runs daily at 10:53 UTC instead of weekly on Fridays, in his small Sonnet session. The other crew keep their schedules.

## 2026-11-22: Video backgrounds, test cheapest for a month (owner, in the HQ: "Video backgrounds: which storyboard?": "Cheapest: Seedance Mini"; "test cheapest for 1 month")

From 2026-11-23 to 2026-12-22 inclusive, the FIRST post of each air day animates 3 of its painted shots (the hook's, then two spread across the Short) with Seedance 2.0 Mini on Higgsfield (`src/animator.py`, 5 s clips made from the shot's own painted still); every other shot stays painted; type, music, sound and mastering are unchanged. At most 3 generations (about 15 credits) a day, a daily ledger, clips cached beside the stills so the rehearsal pays and the live post reuses. No Higgsfield credits (the account is on the free tier until the owner buys a plan) = painted stills, logged plainly. Ledger test `video-bg` in `data/marketing_tests.json` (day-3 views against the same day's painted Shorts); records in `data/video_bg.csv`. Off by itself after 2026-12-22. UNVERIFIED: Higgsfield's docs list no "mini" model id; `VIDEO_BG_MODEL` holds the guess.

## 2026-11-24: The old-hooks test runs 7 more days (owner, in the HQ: "Keep the old hooks and the comment line?: Test 7 more days")

The first 3-day run (Nov 20-21; the posting outage cut Nov 22) favoured the old style: 163 median views on day one against 109 for Nov 16-19 (1.5x, 6 Shorts against 12). The same test runs again Nov 24-30 (news tie-ins paused, "Share your thoughts in the comments." back) and ends by itself; Cicero judges it on Dec 2 and the owner decides what stays.

## 2026-11-24: Wallpapers as free + paid (owner, in the HQ: "I dont think we can sell the wallpapers unless we sell them low quality for free then sell high quality for 5 bucks")

Each pack comes in two versions: a free one (lower resolution, a small channel mark, fewer wallpapers) to give away, and the full-quality pack for $5. The owner lists both on Gumroad.

## 2026-11-24: Long videos, every other week (owner, in the HQ: "Long videos: 5-10 minutes on one Stoic theme": "Every other week, 5 minutes (free)")

A real long video on one Stoic theme (anger, discipline, letting go...), 16:9, Brian narrating an original script of 650-750 words (under 4,500 characters, the ElevenLabs Starter budget) that walks through 4-6 verified quotes from Marcus Aurelius, Seneca and Epictetus, painted scenes in the channel's look, chapters, the music bed at a low level, mastered to -14 LUFS. Every other Sunday from 2026-11-29 (`scripts/long_form.py`, `.github/workflows/long-form.yml`); the crew writes each script from the quote shelf. Paintings use the free Cloudflare allowance at night (Friday and Saturday 20:47 UTC). NO new cost; the render stops plainly if the month's ElevenLabs characters cannot cover the script. The FIRST one goes to the owner as a PRIVATE preview with an HQ card (`long-form-preview`: Publish it / Change it first) before anything is public; later ones follow his answer (`data/long_form/state.json`, `public_after_approval`, set by `python3 scripts/long_form.py approve`). First script: "Anger Costs More Than the Insult: 3 Stoic Lessons".

## 2026-11-24: Sell the Stoic Reset from the Shorts (owner, in chat: "Idea: we need to entice peopl to buy something off gum road on the shorts. And we have to make it feel like they need it or itll chnage thier life forever")

One Short a day, the 19:00 UTC one (the day's third post), ends with a pitch for The Stoic Reset (the 30-day guided journal, C$5.99) for 14 days, from 2026-11-25 to 2026-12-08, as Cicero's test `journal-cta` (`src/journal_cta.py`, gated on the ledger; it switches itself off). Brian reads one closing line after the quote ("If this one hit home, the Stoic Reset is thirty days of exactly this.", 14 words); an end card shows for the last 2.5 s in the v2 type (THE STOIC RESET, RESET in red / 30 days. One page a day. / Link on our channel page); the Short's pinned comment is the pitch (links in Shorts comments are dead, so it points to the channel page); its description keeps the journal line with the tracking link `?ref=short-cta`. The pitch stays TRUE: no promise that it changes anyone's life forever, no fake scarcity, no invented reviews (YouTube and Gumroad act on misleading claims, and it would break the channel's trust); the urgency is the viewer's own struggle and one clear step. 2026-11-24's 19:00 Short is left out (it airs unpainted: the painting allowance ran out). Verdict on views at 3 days against the day's other Shorts; sales are read by the OWNER in Gumroad's dashboard for ref `short-cta` until the HQ idea `idea-gumroad-hq` gets the bot an API key.

## 2026-11-25: The emotional look on every Short (owner, in the HQ: "The emotional look: switch?": "Switch every Short")

Every Short that airs from 2026-11-26 is in the emotional look, on top of the painted look: faces first (close-ups, wet eyes, hands that grip and hold), warm rim light at dusk, a faster open (the second shot by ~1.5 s), a deeper push-in on the hook shot, a punchier red word. It answers the owner's 2026-11-24 ask: "Improve visuals once more and wow factor needs to be there get people emotional it gets clicks". The switch is keyed to the AIR day (`REEL_EMOTION_FROM: "2026-11-26"` in daily-short.yml AND edit-preview.yml; `daily_post.emotion_wanted`), so a Short always airs in the look it was rehearsed in and reuses its painted stills: the 2026-11-25 Shorts kept the plain painted look. The face-first shots are each quote's `scenes_emotional` (Plutarch writes them; `scripts/shelf.py check` holds the rules); a quote without them gets the emotional light, grade and pacing on its usual shots. The design lab's "current" look is now the emotional one; "plain" is the painted look without it. To undo: `REEL_EMOTION_FROM: ""` in both workflows.

## 2026-11-29: Explain the quote in plain English, then pitch the journal (owner, in chat)

"The shorts need to explain the quotes more clearly in plain english/ a more modern explanation of the quotes. Make the shorts an explanation of the quote rather than just reading it over. Keep the hook but after the hook there should be either a reading of the quote followed by an explanation or an explanation inbetween saying the quote. After the explanation the stoics journal should be advertised based on the quote to learn more about it or practice stoicism"

Every Short becomes: the hook (kept as it is) -> Brian reads the quote -> Brian explains it in plain, modern English (25-35 words, second person: take the shame off, then one thing to use today; doctrine §5, §8, §12) -> one spoken line that ties THIS quote to The Stoic Reset (true, no promises: decisions 2026-11-24), with the journal end card. The structure chosen: the reading, then the explanation (the owner's first option). Each quote carries its own `explain` and `pitch` on the shelf (Varro writes them; `scripts/shelf.py` checks them). Built behind a date-keyed switch (`REEL_EXPLAIN_FROM`, like the emotional look): the owner sees a before/after first (their standing rule for format changes), then it is on for every Short from the next rehearsal. The journal pitch then rides on EVERY Short, which ends the `journal-cta` test (third Short only) early. Voice budget: ~400 characters a Short; each Short is voiced once (the rehearsal's voice is reused when it airs): ~36k a month for the Shorts plus ~9k for the long videos, against the Starter plan's 40k.


## 2026-12-01: The journal pitch must hit home: long game, real urgency, a challenge (owner, in the HQ, on the explained Short's before/after)

"not yet its great I love the new one but the messge just doesnt hit home enough it needs to entice me that this thing is going to change my life. People arent going to take the thing if they think its easy to get we need to create urgency and focus on the long term idea of this how do we retain thier attention while also bringing them into buying the product that will show them how to change thier life."

What changes (the explained Short only; the 19:00 `journal-cta` test card is untouched): the pitch sells who he becomes after thirty days of practice, as a challenge (thirty days of showing up, not a quick fix), flows from the explanation's "one thing to do today", is 10-24 words (about 6 s), and carries real urgency ("Day one is tonight"). Still true, no promises (decisions 2026-11-24): `shelf.explain_problems` refuses "will change", guarantee(d), forever, overnight, instantly, 100%, last chance, limited, only today, hurry, spots left and any "Day <number>" other than "Day one"; "change your life" / "who you become" alone are allowed as aspiration. The explained end card has its own copy (`journal_cta.EXPLAINED_CARD_LINES`: THE STOIC RESET / 30 days to the man you keep promising to be / Day one starts tonight. Link on our channel page). `life_in_rome` carries the new pitch; Varro writes the rest in this register (doctrine §12, "The journal line"). A real deadline only if the owner creates one in Gumroad.

## 2026-12-01: The Stoic Reset becomes a novel you read and write in on your phone (owner, in chat)

"we need to upgrade the stoicism journal froma daily guide to a novel masterpeice and get it in a form factor that poeple can easily read on thier phone either through an app or write on to truly immese themeselves in the stoics teachings. I want the cover of the book tohave inspiration from these great covers for famous books. the inside of the book also needs to be simple but elegant with rich sheets." (The covers he sent: Susan Choi's Flashlight and F. Scott Fitzgerald's The Great Gatsby.)

The new edition lives in `product/stoic-reset/` (outline, book text, cover concepts, the phone app, `build.py`). A short novel in thirty chapters: each is a day in the life of Leo, 26, who finds his late grandfather's book of Stoic letters and a card ("THIRTY DAYS. ONE PAGE A DAY. THEN DECIDE WHO YOU ARE."), then the real passage he reads that day (verbatim from `data/sources/`, cited), one practice, and the reader's own page. Phone first: one offline HTML app (cream paper with grain, EB Garamond and Cinzel, a night mode, the reader's writing saved on the phone), then a phone PDF to write in and an EPUB. Three original covers inspired by the two (A The Shore, B The Watcher, C The Red Sun at Night) wait for his pick in the HQ; Day One is written; the other 29 chapters follow his pick. The fiction is fiction; the ancient words are exactly the ancient words; it never promises to change a life (decisions 2026-11-24).

## 2026-12-01: The explained Short is live, with the follow line (owner, in the HQ: "The explained Short, take 2: switch on?": "Switch on, with the follow line")

Every Short that airs from 2026-12-01 is explained: the hook, Brian reading the quote, its plain-English meaning (the quote's `explain`, 25-35 words), then the journal line in the long-game register (the quote's `pitch`, e.g. "Do this for thirty days and it stops being advice. It becomes who you are. The Stoic Reset. Day one is tonight."), ending on the journal card ("THE STOIC RESET / 30 days to the man you keep promising to be / Day one starts tonight. Link on our channel page") with "Follow for tomorrow's" under it. `REEL_EXPLAIN_FROM` and `REEL_END_FOLLOW_FROM` "2026-12-01" in daily-short.yml AND edit-preview.yml, keyed to the air day. A quote without `explain` airs in the previous format. The 19:00-only journal test (`journal-cta`) ends early: every Short now carries the journal. The design lab's "current" look is the explained one; "before" keeps the format until Nov 30. To undo: set both values to "".

## 2026-12-01: The Stoic Reset's cover is The Card (owner, in the HQ: "The new Stoic Reset: which cover? (take 2)": "The Card")

After the first three concepts ("it doesnt fit the vibe of the book keep the same style as the text but the front needs to be less copying of the boks and more of its own style with stoicism sort of feel"), the covers were redrawn in the book's own look; he picked The Card: the grandfather's index card on cream paper with gold rules, "THIRTY DAYS. ONE PAGE A DAY. THEN DECIDE WHO YOU ARE.", the title in Cinzel with RESET in red (`product/stoic-reset/covers.py` `cover_card`, the app's default cover). Varro writes Days 2-30 next.

## 2026-12-01: The link page stays on the shelf (owner, in chat: "keep the linktree on the shelf for now")

The link page is built (`site/links.html`: the Stoic Reset journal, YouTube, TikTok, Instagram and the shop, in the book's look; a private preview at https://claude.ai/artifact/Hio492FghG1rcsDUwbme3S) but not published: GitHub Pages stays off and `links-page.yml` runs only by hand. To take it off the shelf: the owner turns on Pages (Settings > Pages > Source: GitHub Actions), then the workflow is run once.

## 2026-12-01: The search titles stay until Dec 6 (owner, in the HQ: "Titles: back to the hook alone?": "Keep them until Dec 6")

Views per Short fell from Nov 23, the day search phrases went into every title; other changes landed the same week. The owner chose to wait for Cicero's verdict on `titles-search` (Dec 6) rather than roll the titles back early.

## 2026-12-02: A feedback round, three days of asking (owner, in chat: "ask our audience in the enxt shorts what they want to see next to get actual feedback on the videos tell them to share in the comments what you enjoyed")

Overrides the 2026-11-16 "no ask to comment" decision for this round only (newest wins). Shorts airing 2026-12-02 to 2026-12-04 (9 Shorts; `data/feedback_ask.json`, `src/feedback_ask.py`, keyed to the air day): Brian says "What did you get from this one, and what should we make next? Tell me in the comments." (explained Shorts: after the explanation, before the journal pitch line, captioned like it; other Shorts: closing the narration after the quote), the pinned comment asks the same instead of the journal pitch, and the description's question line is the feedback line (no "Share your thoughts" suffix twice). Off outside the window, everything as before. Viewers' top-level comments on Shorts posted from 2026-12-02 are kept without names in `data/audience_comments.csv` (by `scripts/reply_to_comments.py`); from 2026-12-05 Cicero runs `scripts/feedback_digest.py` (`data/feedback_digest.md`) and reports the top three requests and what people enjoyed.

## 2026-12-04: Long video, new cut 2 goes public; the channel rename and About rewrite are dropped

- HQ "Long video, new cut 2: publish it?": owner said "go". `python3 scripts/long_form.py publish-preview` (workflow `long-form.yml`, `-f step=publish`, which only publishes: no painting, no render) sets `public_after_approval` and makes the current private preview (`current_preview`, mREa6JQYVC4) public through the YouTube Data API, records `published` in `data/long_form/state.json`, logs one HQ line; a second run does nothing. Later long videos upload public by themselves (`privacy()` follows `public_after_approval`).
- HQ "Rename the channel for search and rewrite its About": owner said "Stop". The `python scripts/channel_seo.py apply` step is removed from `daily-short.yml`: the bot no longer touches the channel's name, About or keywords. The About stays as it is now; the rename is dropped. `scripts/channel_seo.py` stays in the repo, unused.

## 2026-12-06: Every Short ends with a subscribe line (owner, in chat: "add to the end of each reel if you liked this content and want to learn more about stoicism consider subscribing")

The last words of every Short, after the journal pitch, are the owner's own line in Brian's voice: "If you liked this content and want to learn more about Stoicism, consider subscribing." It is one fixed clip, voiced once and reused from the voice cache, so it costs no ElevenLabs characters after the first time. The spoken words show on screen as they are said; the journal card and the "Follow for tomorrow's" line stay (the follow line won 2.6x subscribers per 1,000 views on Dec 6). Switched on by air day (`REEL_SUBSCRIBE_FROM` in daily-short.yml AND edit-preview.yml, like the other date switches; `REEL_SUBSCRIBE` 1/0 overrides for the design lab). Cicero tracks it as `subscribe-line` (subscribers per 1,000 views and day-3 views against the 14 days before); a loss goes to the owner, never an automatic undo. The hook rule in doctrine (a hook never asks for comments, likes or subscribes) is unchanged: this is the ending, not the hook.

## 2026-12-07: Four answers in the HQ (owner)

- **"Keep the painted look and three Shorts a day?": Keep both.** The painted look and three Shorts a day stay. The Nov 27 card's per-Short losses came while the whole channel was down 47%; views were 458 a day on Dec 7, up from 197 the week before.
- **"Use 'Nobody is coming to save you.' as a hook?": no.** It stays out (doctrine 5: a hook must never land as shame). The other 14 hard hooks (`hookSet: hard-1`) run; Cicero's verdict is due Jan 3.
- **"New books for the quote shelf, picked to fit those hooks": Go.** New source: Seneca's dialogues in Aubrey Stewart's 1889 translation (public domain): *Of Anger* and *Of the Shortness of Life*, mined for lines that answer the hard-hook problems, each verified word for word and cited. Seneca's letters, Epictetus and Marcus stay in use. **Musonius Rufus is held back:** the only full English translation of his lectures (Cora Lutz, 1947) may still be under copyright, so he is never quoted until that is confirmed. The modern books on the card (Robertson, Irvine, Pigliucci) are for the owner's own reading, never quoted on air.
- **"Journal and wallpaper sales in the HQ": Go.** It needs the owner's Gumroad access token as the GitHub Actions secret `GUMROAD_ACCESS_TOKEN` (never in chat, the HQ or a commit). Because the repository is public, the bot saves only daily totals per product (sales and revenue), never who bought.

## 2026-12-13: All three Shorts in the morning (owner, in chat: "just move it to the morning from here")

Answer to the HQ card "Move the evening Short into the morning?". `POST_SLOT_HOURS` "0,4,8" (was "0,7,19") and `MIN_GAP_HOURS` 4 (was 5) in daily-short.yml: the three Shorts go out between midnight and noon UTC. Why: our reach by upload hour (Cicero, Dec 11): 00-03 UTC 1.23x their week's views, 04-07 1.01x, 08-11 1.14x, 12-15 0.66x, 16-19 0.68x, 20-23 0.81x. GitHub also starts the evening posting runs hours late or drops them (Dec 11 lost its evening Short, and a late one pushed the next day's Shorts into the weak afternoon); morning runs come close to on time. The off-the-hour crons moved with the slots (13/41 past 00, 04 and 08 UTC, plus 05:47, 06:47, 09:17 and 09:47 for a slipped post). Spare painting (`src/spare_paint.py`) may now start from 12:00 UTC (was 20:00), still only once today's Shorts have aired and tomorrow's first is rehearsed and painted. This supersedes the 2026-11-13 "in the evening" part of the third-Short decision (newest wins).

## 2026-12-16: Three changes from the growth plan (proposed in the owner's Claude Duet chat on 2026-12-14; owner in the chief chat: "Okay, do it")

The owner also said: "Nothing else changes with this yes: no change to look, voice, music, cadence or prices."

1. **The third daily Short (the 08 UTC slot) airs the formats that win on other Stoic channels** (data/scout.md): short lists ("3 things a Stoic never tolerates") and one-minute true stories (Diogenes and Alexander), still with verbatim, cited quotes. The first two Shorts of the day stay as they are. Live from the air day named when it ships.
2. **Shorter ending on every Short: the spoken journal pitch line is dropped** (its journal-cta test lost, 0.42x), and so is the journal end card that went with it. Kept: the plain-English explanation, the "Follow for tomorrow's" line and the spoken subscribe line. The journal stays in the description and the pinned comment.
3. **News-tied hooks are switched off** (Fama's topical plan; its test lost, 0.33x). Hooks come from the shelf as before, with the pain-first set (hookSet hard-1/hard-2) still running.

## 2026-12-16: Claude Duet can make changes too (owner, in the chief chat: "make sure Claude Duet can also make changes")

The owner's Claude Duet chat ("Stoic Shorts hub and growth plan") works on the channel alongside the chief. A change it sends to the chief chat with the owner's Allow counts as the owner's own decision: the chief acts on it without asking again, under the usual rules (a decisions.md entry naming Duet as the source, rehearsal and live workflows in step, tests, a note in the HQ), and still never on anything the decisions log or doctrine forbids. When the repository is attached to the Duet chat with push access, it may also change the repo itself under the same rules (read CLAUDE.md first; push to main; never force-push).

## 2026-12-16: Third-slot credits, a preview door and two weeks of entries (owner, in the chief chat: "Okay, do it, but make sure Claude Duet can also make changes"; chief, same day)

Follow-through on change 1 above, still OFF (`REEL_THIRD_FORMAT_FROM` empty in both workflows).
- **Never misattribute:** a speaker quoted inside another author's book is credited as the bot always has ("Agrippinus, quoted by Epictetus"): `author` "Diogenes", `citation` "quoted by Plutarch, Life of Alexander 14, trans. Aubrey Stewart" (or "quoted by Diogenes Laertius, Lives of the Philosophers 6.N (Diogenes), trans. C. D. Yonge"); the screen reads DIOGENES with "quoted by Plutarch, Life of Alexander 14" under it. The shelf refuses a speaker credited with a book he did not write.
- **A real preview door:** `edit-preview.yml` takes `third_id`; that run rehearses the named entry whatever the slot (DRY_RUN, Brian), and touches the up-next release and the HQ only with `up_next` also true. Claude Duet may use it under the Duet rule above.
- **Two weeks of entries:** `data/third_slot.json` holds 14 (7 lists, 7 stories), every quote verbatim and cited; stories are 120 spoken words or fewer.


## 2026-12-16: The third-slot formats go live from air day 2026-12-17 (chief, under the owner's "Okay, do it")

`REEL_THIRD_FORMAT_FROM` "2026-12-17" in daily-short.yml and in both places in edit-preview.yml. The third Short of each air day (the 08 UTC slot) alternates a list and a one-minute true story from data/third_slot.json (14 entries, 7 of each), first "3 things a Stoic never does". A real rehearsal of that list passed first (Brian's voice, the listen-check, the paintings with one repaint by the inspector, 41.5 s, the shorter ending). Any failure falls back to the day's normal edit.

## 2026-12-17: Whoever does the work fixes what's broken without waiting for a yes (owner, in his Claude Duet chat: "theres too many approver issues if a problem needs fixing get the agent tasked at the work full approval over soolving the problem they know best", then "Yes, tell the bot")

- When something in the bot is broken (a failed upload, broken painting or voice, a bug in the code, a fault in a Short's format such as a cut-off card, a wrong credit or a blocked post), the chief or the crew member whose work it is fixes it at once: test it, ship it, then tell the owner in the HQ what broke, what changed and from which air day.
- Still his call first: spending money, new accounts, messages or posts to people in his name, and anything that changes one of his decisions (the look, voice, music, cadence, product, prices). A fix may restore what he chose; it never replaces it.
- This widens the 2026-11-11 autonomy rule for fixes only. New tests and ideas keep that rule: words-and-timing tests may start; everything else is an idea card.

## 2026-12-17: Take risks with the style: a style lab on the 04 UTC Short (owner, in his Claude Duet chat: "take some risks and play around with the styles of our shorts dont be afraid to go off thats how we coudl potentially get a outlier video")

Newest wins over the 2026-12-16 "no change to look, voice, music" for the lab slot only. The evidence (Dec 17): no Short has passed 1,255 views; Oct/Nov Shorts ran about 12 s and were watched 91-105% (they looped), the explained Shorts since Dec 1 run about 31 s and are watched 71%.
- The 00 UTC Short is the control (unchanged). The 08 UTC lists and true stories keep running to Dec 31.
- The 04 UTC Short is the lab from air day 2026-12-18 to 2026-12-31: a different bold style each day, each style aired at least twice, judged by day-3 views against the same day's 00 UTC control. A style that beats the control 2x, or any Short past 5,000 views, gets the next three lab slots at once.
- Limits: no spending beyond current plans and credits (ElevenLabs plan, Cloudflare's free allowance, the music library), every quote verified, doctrine's no-shame rule.

## 2026-12-17: How the style lab is built (implementation of the entry above; chief's brief, built by a helper agent)

- Live from air day 2026-12-18: `REEL_STYLE_LAB_FROM "2026-12-18"` / `REEL_STYLE_LAB_UNTIL "2026-12-31"` in daily-short.yml and in both places edit-preview.yml carries the third-slot switch; the 04 UTC (second) post of each air day airs, in turn, one_punch, words_on_black, fast_cut, new_voice, contrast (so each airs 2-3 times in the 14 days). Experiment in posts.csv: `style:<name>:<edit id>`; the ledger test is `style-lab`. The explicit switch for the design lab is `REEL_LAB_STYLE` (not `REEL_STYLE`: that is the renderer's own pack switch) and the `style` dispatch input of edit-preview (DRY_RUN).
- The new narrator is ElevenLabs' premade "Bill - Wise, Mature, Balanced" (old, American male, id pqHfZKP75CvOlQylNhV4, on every plan); posts.csv `voice_name` logs "Bill". If anyone else speaks, the day's normal edit airs in Brian.
- fast_cut airs the approved track `el_bass_felt_dark` (90 BPM, "felt piano motif over pounding low drums", taiko and braams): the most percussive of the approved tracks; the unapproved gospel stomp is more so, but only approved tracks may air.
- Contrast hooks are behaviour-based, never "weak men" (doctrine 5): data/style_lab.json.

## 2026-12-20: Relatable to this week's news: six hand-written topical Shorts, one a day from Dec 21 (owner, in his Claude Duet chat: "we need to focus on being relatable in todays world how do we make our shorts relate to the news today ... gta6 came out ... ai accelerates and is doing math and physics at speeds faster than humans peopel are afraid of ai taking thier jobs and ai destroying financial infrasturture", then "send even more robert downey juniors story is massive today or this week shift it to something stoic and clavicualar aswell is big today")

- The first Short of each air day (00 UTC) from Dec 21 to Dec 26 is a hand-written topical edit. It opens on the viewer's own worry and is answered by a verbatim, cited quote, explained in plain English. Topics: Robert Downey Jr.'s public comeback (told with respect: only well-documented facts, and the pictures never depict him); GTA 6 is out (light, on time); AI taking jobs (what is in your control); AI and money, the fear of a crash (fortune and losing what you own); AI out-thinking people (character over talent); the looksmaxxing trend (the trend, never a named person).
- Not Fama's automatic news hooks: those stay off. No political Short: the owner named Trump news, but the doctrine never takes a political side.
- Read the results knowing YouTube's Shorts feed has not been showing the channel since Dec 16 (data/youtube_health.md).

## 2026-12-20: How the topical Shorts are built (implementation of the entry above; Varro's brief, built by a helper agent)

- New optional shelf field `"air_day": "YYYY-MM-DD"` (`scripts/shelf.py` validates it: a real date, one entry per day): `edits.pick` airs that entry on the FIRST post of that air day (no post row dated that day yet; `airday.today()`, REEL_TODAY in rehearsals), ahead of the owner's personal entries, hookSet quotes and the rotation. Before its day the rotation holds it back; once aired it is used like any quote and never airs twice; if its day passes unaired it is an ordinary unaired quote. The style lab (2nd post) and the third slot (3rd) come after the first post and never see it. `scripts/up_next.py need` calls `edits.pick(rows, day)` with the air day it computes, so the rehearsal names the same entry. Tests: `tests/test_air_day.py`.
- The six entries (00 UTC, Dec 21-26): `transformed_not_reformed` (Robert Downey Jr., Seneca Letter 6), `value_any_time` (GTA 6, Seneca Letter 1), `wealth_health_reputation` (AI and jobs, Epictetus Discourses II.19), `nothing_we_can_own` (AI and money, Seneca Letter 72), `show_what_is_in_thy_power` (AI out-thinking us, Marcus 5.5), `adorn_your_will` (looksmaxxing, Epictetus Discourses III.1; no person named). Robert Downey Jr. facts stated (description only, with respect; the paintings show an anonymous man): arrests and prison in his years of addiction, sober since 2003 by his own account, Iron Man in 2008, an Oscar in 2024 for Oppenheimer (Wikipedia; Khaleej Times and Yahoo profiles).

## 2026-12-26: Three Shorts a day stay (owner, in the HQ: "Keep three a day"), and nothing is blocked on the channel (owner, in chat, with a YouTube Studio screenshot: no copyright strikes, no Community Guidelines strikes)

Answer to the HQ card "Slow down while YouTube isn't showing our Shorts?". The drop from Dec 16 matches a Shorts outage YouTube confirmed on Dec 21, not a limit on the channel (data/youtube_health.md, which corrects the Dec 20 reading).

## 2026-12-26: "theres a way to 10x our views can you find it?" (owner, in chat): the lever is how many people stay, and "5 Rules" lists hold them best

- **What was found.** No switch does it. YouTube shows a Short to a few people and widens it when they stay. On this channel a median 33% stay past the first seconds (engaged views / views, 340 Shorts with 40+ views). June's five "5 Rules ..." lists kept 54%, against 40% for the 14 other Shorts of the same days; they beat those on views 4 days of 5 (median 825 against 672, so 1.2x, not 10x) and are the two most viewed Shorts ever (1,266 and 1,265). Single "Rule N" Shorts (Jul-Aug, 20) did 1.9x their days' others. Small Stoic channels' breakouts include the same shape ("4 Habits That Make You Impossible to Push Around", 115k views on about 1,000 subscribers).
- **What changed.** Under the owner's style-lab yes (2026-12-17: "take some risks and play around with the styles"): the 04 UTC slot airs five "5 rules ..." lists on Dec 27-31, the last one a New Year's list. June's rules were invented and credited to philosophers; these say a plain rule, then the verbatim, cited quote behind it. The 00 UTC control and the 08 UTC lists and stories are unchanged; no change to look, voice, music, cadence or prices.
- **Fair numbers.** The outage days (Dec 16-22) are out of every test; the style lab, third-slot and hard-hooks tests end 5, 6 and 7 days later (Jan 5, 6 and 10).
- **Next.** Decide on Jan 3-5: at 2x the control the lab gives the lists three more slots (new entries are written then); putting them in the other two slots is the owner's call.

## 2026-12-28: Lists only at 08 UTC, then words on black in the lab (owner's Dec 28 ask for work on "the quality and performance of the Shorts", sent through his Claude Duet chat with his Allow)

The 18 Shorts since the feed came back (Dec 23-28): lists and "5 rules" 104, 87, 43, 17, 4 views; words on black 31, 108; true stories 8, 6, 14 (three aired; the message counted four); hand-written news Shorts 0, 5, 16, 4; ordinary edits 44, 16.

1. **08 UTC: lists only from Dec 29.** The one-minute true stories are paused (`third_slot.STORIES_PAUSED_FROM`). Ten new lists, every quote verbatim and cited; if the lists run out the slot airs a normal edit, never a story. Cicero's third-slot verdict (Jan 6) is judged on the lists (`judgedOn`).
2. **04 UTC: words on black Jan 1-5**, after the "5 rules" run ends Dec 31 (`style_lab.RUNS`): the lab's remaining slots.
3. **00 UTC is the unchanged control. No news-tied Shorts for now** (Fama's hooks stay off; the hand-written run ended Dec 26).
4. **Fixed without asking** (his Dec 17 rule):
   - Words on black aired on washed-out grey: the darkness check failed it three times a Short and each retry brightened it. It is black now.
   - Pictures went missing or stayed flawed: Cloudflare's free paint is a rolling 24 hours, not a day that resets at midnight. The bot counts it that way now, uses 9,400 of the 10,000 instead of 8,000, and lets a "5 rules" Short paint all eleven pictures and their repaints in one run.
   - Seven scenes with a mirror or a reflection passed the shelf but the painter refuses them and paints a generic picture instead ("5 rules to stop overthinking" aired a mountain temple). Rewritten; the shelf refuses such scenes now.
   - The source line of three stories ran off both sides of the screen. Long sources wrap onto two lines.
   - The citation checker misnumbered every chapter after 37 of Seneca's Of Anger III. Fixed before one aired.

Not changed: look, voice, music, three Shorts a day, prices. Topping up the Anthropic key costs money, so it stays the owner's call.

## 2027-01-01: Three side channels, built for him (owner, in chat: "make this easer for me and complete the tasks automatically and just ask me for signins when needed and whatever else you need set up just go ahead and use my laptop to prompt me")

His answer to "Should I build all three channels (history stories, animal facts, science and space facts) in a new public GitHub repo called side-shorts, with posting off until you say go?" (the plan came from his Claude Duet chat on 2026-12-31).

- They live in their own PRIVATE repo, soicism2026-ex/side-shorts (this session may only create private ones; it also keeps the code to himself). Nothing in this repo changes: posting, workflows, secrets, ElevenLabs and Cloudflare stay the Stoic channel's.
- Made simpler than the plan: real paintings, NASA pictures and species-checked photos instead of generated ones, so no second Cloudflare account and no stock-video keys. He only signs in.
- Posting there stays off until he says go.

## 2027-01-01: "5 Rules" lists go on, taking turns with the lists of three at 08 UTC from Jan 2 (the open card "Keep the 5 Rules lists going after Dec 31?", taken as a yes from the owner's "complete the tasks automatically and just ask me for signins when needed", in chat, in answer to the message that named the card as still open)

`third_slot.RULES_TURNS_FROM`. They held 52-54% of viewers past the first seconds (lists of three 42%, the day's first Short 31%) and were the most watched Short of their day on Dec 27, 28, 30 and 31. Four new ones are queued, every quote verbatim and cited. Undone by setting that date far ahead.
