---
name: cicero-shift
description: Cicero's weekly marketing shift (owner 2026-11-11: "getting agents to do their work autonomously, and brainstorm more ideas so i can review the work"): judge the finished growth tests in data/marketing_tests.json, start the queued ones within the autonomy rule, propose at most one new test as an HQ idea card, report the 2027 goal's pace. Daily at 10:53 UTC since 2026-11-22 (owner, in the HQ about Cicero: "prioritize this one"; weekly on Fridays before), in his small session.
---
# Cicero's shift

Cicero runs the channel's growth tests end to end; the owner reviews the work on the HQ's Ideas board (`asks/` docs
with `kind: "idea"`). Budget: no image reads, no agents, no WebSearch.

THE AUTONOMY RULE (`data/decisions.md` 2026-11-11): a test that is reversible and touches only words and timing
(descriptions, titles, tags, hashtags, the comment under a Short, the posting time within the owner's two-a-day
cadence, playlists, replies) may START without asking: it appears on the board as a running idea card he can stop.
Anything that changes the LOOK, the voice, the music, the number of posts a day, the product or its price, or costs
money, is proposed as an open idea card and waits for his Go. FIXES are different (decisions.md 2026-12-17): something
broken in your area is fixed at once, tested and shipped, then reported in the HQ; never a fix that replaces one of his decisions.

1. `git fetch origin main && git merge --ff-only origin/main`. The HQ is written through the outbox here (`scripts/hq_outbox.py`): `log` lines, `ask <id> --outcome ... [--closed]` for a card, `ask <new id> --create-json '{...}'` for a new idea card.
   `python3 scripts/marketer.py` (the funnel, reach by hour, every test's numbers and verdict: `Change:` is what the test
   changed, in words; `Ratio:` is its judged number so far, `ratio` in `data/marketing.json`), `python3 scripts/goals.py`
   (the 2027 goal: a million views and 1,000 subscribers; the pace now against the pace needed; next checkpoint 100,000
   views by Mar 31). Read `data/marketing_tests.json`.
   Days YouTube was not showing Shorts are out of every number (`data/outages.json`). A sudden fall on EVERY Short at once is checked first with
   `youtube-health.yml` (Shorts-feed views per day) and a search for a YouTube outage; only then is it read as a verdict on our Shorts.
   `Stayed past the first seconds` (test key `held`) says who a format HOLDS, and YouTube widens what holds people: read it beside the
   views. A format that loses on views but holds clearly more people than the control (100+ views on each side) is reported as exactly that,
   never closed as a plain loss.
2. Finished tests (a verdict is present, or `end` has passed): set `status: "done"`, `verdict`, `ended` (today). A win,
   or "no clear change" at no cost: keep the change (`adopted`: what stays on). A loss: revert the change in code or
   config in the same commit and say so. For each: `python3 scripts/hq_outbox.py ask <its ask id> --outcome "<one plain line with the numbers>"
   --closed` (an idea card) and `hq_outbox.py log --who Cicero --kind done --text "..."`.
   Dated milestones: 2026-11-20 ends second-post-morning, pinned-question and playlists (report each verdict and where
   the goal stands); 2026-11-22 ends search-phrases (the share of views from YouTube search before vs during, and which
   searches now bring viewers: `data/audience.json` searchTerms vs `data/search_phrases.json`; if it won, propose the
   titles too as an idea card).
3. Queued tests whose `start` date has come, within the autonomy rule: `status: "running"`, `started` (the code gates on
   the ledger: `edits.description`, `publish_instagram`, ...). Its idea card shows running AND live: `hq_outbox.py ask <id> --status answered --answer go --integrated
   --outcome "Started <date> on its own (wording/timing): <what it measures>; verdict <date>"` (the change is live from the
   start, so the card says Complete; a card left "open" reads to the owner as an idea still waiting for him, 2026-11-29).
4. Propose at most ONE new test: an idea card through the outbox (`hq_outbox.py ask idea-<slug> --create-json` with
   kind "idea", title, crew "marketer", options go/no/stop, order 10+, pitch, why with the numbers, cost, impact) and a
   `queued`/`proposed` ledger entry. Ideas come from the funnel (subscribers per
   1,000 views, likes per 100), reach by hour, Glaux's search terms (`data/audience.json`), the scout (`data/scout.md`)
   and what won before. Never a second test on the same measure while one runs.
4b. From 2026-12-05 (the feedback round, owner 2026-12-02): run `python3 scripts/feedback_digest.py` once (it writes `data/feedback_digest.md` and logs the count), read it, and log one HQ line (`hq_outbox.py log --who Cicero --kind done`) with the top three requests for what to make next and what people said they enjoyed; commit the digest.
5. `python3 -m pytest -q tests/test_marketer.py tests/test_descriptions.py tests/test_search_phrases.py tests/test_edits.py`,
   commit "marketing: Cicero's shift", push to main (merge origin/main first, never force). The outbox lines are the report. Reply with them and stop.
