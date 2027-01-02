# Marketing: how the channel reaches people

_Updated 2027-01-02 by Cicero (scripts/marketer.py, free, no paid API)._

## The funnel

- Views a day, last 7 days: **105** (the 7 before: 47, +123%)
- New subscribers a day: **0.4** (the 7 before: 0.4); 339 in all
- Subscribers per 1,000 views: 4.1
- Likes per 100 views (Shorts of the last 14 days): 3.7

## Reach by upload hour (UTC)

Each Short's day-1 views against the Shorts aired within a week of it.

| Hour (UTC) | Shorts | Reach vs its week | Stalled (<0.4x) |
|---|---|---|---|
| 00-03 | 122 | 1.17x | 22 |
| 04-07 | 44 | 1.03x | 7 |
| 08-11 | 101 | 1.14x | 17 |
| 12-15 | 43 | 0.66x | 11 |
| 16-19 | 65 | 0.69x | 12 |
| 20-23 | 58 | 0.83x | 11 |

## Who watches (last 28 days, pulled 2027-01-02)

- Countries: US 70%, IN 27%, PH 2%, CA 1%, GB 0%, ID 0%
- How they find the Shorts: SHORTS 88%, YT_SEARCH 9%, YT_CHANNEL 2%, YT_OTHER_PAGE 1%, SUBSCRIBER 0%
- Subscribed or not: UNSUBSCRIBED 96%, SUBSCRIBED 4%
- What they typed into YouTube before watching (since June): "stoicism" (62), "stoic" (21), "stoic views on friendship" (21), "trampling" (20), "stoicism motivation" (19), "marcus aurelius" (18), "stoicism marcus aurelius" (18), "epictetus" (11), "marcus aurelius meditations" (11), "stoicism philosophy" (11)

## The goal

- **A million views and 1,000 subscribers in 2027** (by 2027-12-31)
- Views in 2027: 170 of 1,000,000 (behind; 216 a day now, 2,754 needed)
- Subscribers: 339 of 1,000 (behind; 1.2 a day now, 1.8 needed)
- Next checkpoint 2027-03-31: behind
- Every test below is judged by whether it moves these numbers.

## Tests (one change at a time, each only with the owner's yes)

### Does the second Short reach more people in the morning than in the afternoon?

- Status: **done** since 2026-11-06
- Change: The second Short goes out from 07:00 UTC (about 3-5 AM Toronto) instead of 15:00 UTC (about 11 AM-1 PM Toronto). Still 2 a day; the evening Short stays put.
- Why: Across 294 Shorts, each against its own week: 00-03 UTC 1.15x, 04-11 UTC 1.0x, 12-19 UTC 0.75x. Since October 19 the afternoon Short got a median 0.63x of the same day's evening Short, and six of them stalled under 90 views.
- Judged by: The second Short's day-1 views divided by the same day's first Short's, for 14 days, against the median before.
- Before: median 0.61x over 18 days
- Verdict: **win**
- Result: Second/first Short day-1 ratio 0.83x vs 0.61x before (1.36x).

### Do a real description and a question under each Short get viewers talking?

- Status: **done** since 2026-11-06
- Change: Every edit's description opens with three short paragraphs about the viewer's own life and asks one question ("💬 Question: ... Share your thoughts in the comments."), modelled on the viral Short the owner sent; the same question is the channel's comment under the Short, instead of "Which line hit hardest? Write it below." On every Short from November 6: the owner wants it on all of them, so it is not an A/B.
- Why: Through November 5, viewers left 5 comments on 51 edits (0.48 per 1,000 views). Comments are one of the signals YouTube ranks on, and a question about the viewer's own life is easier to answer than one about the video.
- Judged by: Comments from viewers per 1,000 views on the Shorts in the new style (14 days from the start) against the Shorts of the 14 days before; likes per 100 views alongside.
- Before: 9 viewer comments on 28 Shorts (1.38 per 1,000 views)
- Verdict: **loss**
- Result: Viewer comments 0.79 per 1,000 views (10 on 35 Shorts) vs 1.38 (9 on 28) before; likes 2.9 vs 4.4 per 100 views. Not reverted: the owner wants a question on every Short, dropped the 'Share your thoughts' ask on Nov 16 and put it back for 3 days in undo-nov16, which now answers that part.

### Do playlists per philosopher bring in extra views?

- Status: **done** since 2026-11-06
- Change: Three public playlists ("Marcus Aurelius quotes: Stoic Shorts", the same for Seneca and Epictetus), with every public edit filed under its philosopher, newest first, and each new Short added the day it airs. A Short the prune bot unlists is taken out, so the playlists show the ones still on the channel.
- Why: Someone who liked one Short can watch that philosopher's others in a row, and the playlists can show up when people search for him.
- Judged by: The share of the channel's views that come from playlists (YouTube's traffic sources), the 14 days after against the 14 before.
- Share of views: 0.0002 before
- Verdict: **no clear change**
- Result: Playlist share of views 0.0002 before, 0.0008 during; free, so the playlists stay.

### Do the searches people make bring more of them to our Shorts?

- Status: **done** since 2026-11-08
- Change: Each Short's description opens with the YouTube search its quote answers ("How to stop overthinking: Epictetus's answer."), a matching hashtag joins #stoicism, and the search goes into the tags. Ten searches, picked from YouTube's own suggestions (data/search_phrases.json, data/search_research.md). The title carries it too only if the owner picks titles.
- Why: Since June, YouTube search brought 225 views, all from broad words (stoicism, marcus aurelius). Searches like "how to stop overthinking" are among YouTube's most popular, and brought us none: our Shorts never use those words.
- Judged by: The share of views from YouTube search, the 14 days after against the 14 before.
- Share of views: 0.0452 before
- Verdict: **no clear change**
- Result: YouTube search share of views 3.5% during vs 4.5% before. Of the ten 'how to' searches none brought a viewer; only 'marcus aurelius quotes' (4 views) matched. Free, so the descriptions keep them; titles-search is the next step.

### Does the crew's new look (painted shots, a hook readable on the first frame, YouTube-level sound) bring more views?

- Status: **done** since 2026-11-12
- Change: Every Short from 2026-11-12: each shot a colour painting from the free FLUX.2 model (inspected before it airs), the v2 type with gold key words, sound mastered to -14 LUFS.
- Why: This month's top Stoicism Shorts are painted, colourful and readable on frame one; ours were washed-out black-and-white stock with a grey first frame and quieter sound.
- Judged by: The median edit's views at 3 days old, the 14 days after against the 14 before.
- Before: median 284 views at 3 days over 28 Shorts
- Verdict: **loss**
- Result: Median views at 3 days 208 (33 Shorts) vs 284 (28) before: 0.73x. The whole channel fell in the same weeks (views a day -47% on the week before, the news-hook and third-Short tests overlapped), so the look cannot be blamed alone. Reverting a look the owner chose is his call: card idea-review-look-cadence.

### Does a follow line at the end of every description turn more viewers into subscribers?

- Status: **done** since 2026-11-22
- Change: The last line of every edit's description, before the hashtags: "One Stoic line a day. Follow for tomorrow's."
- Why: 98% of views come from people who don't follow the channel (Glaux, 28 days to 11-06); it gains about 1.5 subscribers a day and 1,000 by the end of 2027 needs 1.8. The cheapest ask there is.
- Judged by: New subscribers per 1,000 views, the 14 days after against the 14 before (channel_stats.csv).
- Before: 1.81 subscribers per 1,000 views (20 on 11,051 views over 14 days)
- Verdict: **win**
- Result: Subscribers per 1,000 views 4.7 (17 subscribers on 3,619 views, 14 days) vs 1.81 (20 on 11,051) before: 2.6x. The follow line stays on every description. Note the explained Short began Dec 1 with its own follow line, so part of the lift may be that.

### Does a third Short a day, in the evening window, add views a day without starving each Short?

- Status: **done** since 2026-11-13
- Change: From 2026-11-13: three posts a day (MAX_POSTS_PER_DAY 3); the third waits for 19:00 UTC (POST_SLOT_HOURS 0,7,19; the 19:00 and 23:00 crons post it), at least 5 hours apart.
- Why: The 2027 goal needs about 2,740 views a day; two Shorts make about 1,200. Each Short reaches 600 to 950 people in its first days whatever the slot, and the evening slot got 1.15x the reach of its week, so a third post should add roughly 40%.
- Judged by: Views a day (Cicero's funnel, the 14 days after against the 14 before) and the median Short's views at 3 days old, so a third post that only splits the same views shows up.
- Before: median 304 views at 3 days over 28 Shorts
- Verdict: **loss**
- Result: Each Short 203 views at 3 days (31 Shorts) vs 304 (28) before: 0.67x. Three Shorts at 203 are 609 a day against two at 304 (608): the total is flat, so the third Short adds nothing yet and costs nothing. It also carries the journal pitch test. Cadence is the owner's call: card idea-review-look-cadence.

### Does tying a Short's hook, description lead and question to what the US is talking about today add views and comments?

- Status: **done** since 2026-11-16
- Change: From 2026-11-16: Fama (scripts/fama.py) screens today's trends (Google Trends, Wikipedia, Google News) and, when a safe one fits one of the next quotes, airs that quote with a topical hook, description lead, question and tags. The quote is never changed.
- Why: The owner finds the Shorts a bit boring and wants them relevant to today's world. A hook that meets viewers in an event they already know should stop more scrolls and give them something to answer.
- Judged by: the median edit's views at 3 days old, 14 days after against 14 before
- Before: median 336 views at 3 days over 31 Shorts
- Verdict: **loss**
- Result: Median views at 3 days 110 (31 Shorts) vs 336 (31) before: 0.33x on paper. Not reverted: the same weeks with the tie-ins paused (undo-nov16) read just as low, 44 vs 109 day-1 (0.4x), and video backgrounds, the new look and the third Short are all down too, so the whole channel fell and the news hooks are not the cause. They were the owner's own pivot (2026-11-16), so they stay unless he says otherwise.

### Does the search in the title bring more viewers from YouTube search?

- Status: **done** since 2026-11-22
- Change: Each Short's title carries the search its quote answers, e.g. "How to control your emotions | Marcus Aurelius" style: the hook, then the search, then the author. The description lead, hashtag and tags stay as in test search-phrases.
- Why: Test search-phrases put the searches in descriptions, hashtags and tags; the title is the field YouTube weighs most for search, and the owner said yes to it once that test ends.
- Judged by: The share of views from YouTube search, the 14 days after against the 14 before (same measure as search-phrases).
- Share of views: 0.0359 before
- Verdict: **no clear change**
- Result: Share of views from YouTube search 7.1% (189 of 2,658 views) vs 3.6% (437 of 12,179) before: about 2x, but on few views, so the verdict reads no clear change. Free, so titles keep the search.

### Did the Nov 16 changes (news-tied hooks, no comment line) cost views?

- Status: **done** since 2026-11-24
- Change: Nov 20-22, and again Nov 24-30: Shorts open with their own hooks (Fama's news tie-ins paused) and the description's question ends with 'Share your thoughts in the comments.' again. The painted look, the red key words and the owner's personal Shorts stay.
- Why: Shorts posted since Nov 16 average about 105 views on day one, against 186 in October and 265 for the first painted Shorts (Nov 12-15). The Nov 16 changes (news-tied hooks from Fama, and the description no longer ending its question with 'Share your thoughts in the comments.') line up with the drop.
- Judged by: median day-1 and day-3 views of the Shorts posted Nov 24-30 against those posted Nov 16-19 (the first run: Nov 20-21)
- Before: median 109 views at 1 days over 12 Shorts
- Verdict: **loss**
- Result: Second run Nov 24-30: median day-1 views 42 on 20 Shorts vs 109 on the 12 of Nov 16-19 (0.39x). Putting the old hooks and the comment ask back did not bring views back (the first run's 1.5x on 6 Shorts was noise), so there is nothing to revert: the pause ended on its own at its end date and the tie-ins return.

### Do animated backgrounds bring more views than painted stills?

- Status: **done** since 2026-11-23
- Change: From 2026-11-23 to 2026-12-22: the first Short of each day animates 3 of its paintings (the hook's shot and two more) with Seedance 2.0 Mini on Higgsfield, 5 seconds each; every other shot stays painted. At most 3 clips a day. It starts as soon as Higgsfield has credits.
- Why: owner's choice in the HQ, 2026-11-22
- Judged by: day-3 views of the video Short against the same day's painted Shorts, over the month
- Before: median 237 views at 3 days over 35 Shorts
- Verdict: **inconclusive**
- Result: Never ran: all 29 days the Higgsfield clips failed (wrong model address, 4 credits), so every Short aired as a normal painting and the 0.4x on the board measured nothing. Nothing to keep or revert. A real test needs the owner to buy credits and a fixed model address; the card video-storyboard stays open for that.

### Do Shorts with their own hooks and the comment ask beat news-tied hooks over a full week?

- Status: **declined**
- Change: If the owner says Go: keep Fama's news tie-ins paused (the topical test ends) and keep ' Share your thoughts in the comments.' on the question line, for 7 days.
- Why: The 3-day undo test: 163 day-1 views on 6 Shorts vs 109 on the 12 from Nov 16-19 (1.5x); the news-tied test sits at 147 views at 3 days vs 336 before.
- Judged by: Median day-1 views of the Shorts of the 7 days against Nov 16-19 and against the 14 days before Nov 16.
- Before: median 10 views at 1 days over 10 Shorts
- Result: Withdrawn 2026-11-30: the paused-tie-in run did no better than the news-hook run, so a week more of it would not change the answer.

### Does a closing pitch for the journal sell without costing views?

- Status: **done** since 2026-11-25
- Change: The day's third Short (19:00 UTC), from 2026-11-25 for 14 days: Brian reads one closing line after the quote ("If this one hit home, the Stoic Reset is thirty days of exactly this."), a card in the last 2.5 s says THE STOIC RESET / 30 days. One page a day. / Link on our channel page, its pinned comment is the pitch, and its description keeps the journal line with the link https://soicism.gumroad.com/l/cslosv?ref=short-cta. The other Shorts stay as they are. Nothing in it promises more than the product is: a 30-day guided journal, C$5.99.
- Why: Owner, 2026-11-24, in chat: "we need to entice peopl to buy something off gum road on the shorts. And we have to make it feel like they need it or itll chnage thier life forever". The channel has 98% unsubscribed viewers and no sale path inside a Short; the line and card ask once, plainly, and the tracking link shows what it sells.
- Judged by: Views at 3 days of the pitch Short over the median of the day's other Shorts, the 14 days against the days since the third Short began (2026-11-13). Sales: the owner reads Gumroad's dashboard for ref short-cta (the bot has no Gumroad key yet; idea-gumroad-hq asks for one). Retention is not yet read per Short. Days where the pitch Short or the others aired unpainted go in `exclude`.
- Before: median 1.22x over 9 days
- Verdict: **loss**
- Result: The 19:00 Short with the pitch got 0.51x of the day's other Shorts at 3 days over 4 days, against 1.22x for the third Short before (0.42x). Gumroad sales for ?ref=short-cta are not readable by the bot: check Gumroad's dashboard. Nothing to revert: the test switched itself off at its end date, and the explained Short (owner's Go, from Dec 1) now carries the journal line on every Short.

### Do pain-first hooks get more views than the current hooks?

- Status: **running** since 2026-12-06
- Change: 14 hooks that name the viewer's problem in the first second, each on a matching quote (hookSet hard-1); a fifteenth, "Nobody is coming to save you.", waits for the owner's call (doctrine 5 bans it as a closer)
- Why: Owner, in the HQ, 2026-12-04: "Add spme more hard hitting hooks like stop procrastinating, want to build a fulfilling life?, tired of feeling angry?, ect so research on good hooks and look for books to read"; on 2026-12-06 he tapped Go on "15 hard-hitting hooks: name the pain in the first second": "Add these to the hook rotation and match each to a quote about that exact problem. Cicero compares their views with the current hooks after 7 days."
- Judged by: median day-1 and day-3 views of the hookSet hard-1 Shorts against the other Shorts of the same days
- Day 1: hookSet hard-1 median 129 views over 4 Shorts, the same days' others 139 over 6 (0.92x)
- Day 3: hookSet hard-1 median 162 views over 3 Shorts, the same days' others 108 over 4 (1.49x)
- Not counted: small_things_first (2026-12-06) aired "Stuck in a time loop?" instead of "Stop procrastinating. Start here."
- Ratio: **1.49x** (the hard-1 Shorts over the same days' others, at 3 days; 1.2x or more is a win, 0.85x or less a loss)

### Does a spoken subscribe line at the end bring more subscribers per 1,000 views without costing views?

- Status: **done** since 2026-12-07
- Change: Every Short ends with the owner's line in Brian's voice: "If you liked this content and want to learn more about Stoicism, consider subscribing."
- Why: Owner, in chat, 2026-12-06: "add to the end of each reel if you liked this content and want to learn more about stoicism consider subscribing"
- Judged by: New subscribers per 1,000 views, the 14 days from Dec 7 against the 14 before (channel_stats.csv); day-3 views per Short watched alongside, a loss goes to the owner.
- Before: 4.39 subscribers per 1,000 views (18 on 4,104 views over 14 days)
- Verdict: **win**
- Result: 5.97 subscribers per 1,000 views over 15 days (19 on 3,182 views) against 4.39 before (18 on 4,104): 1.36x, a win with no cost found. The line stays on (switched by air day, REEL_SUBSCRIBE_FROM); nothing to revert.

### Do lists and one-minute true stories in the third slot beat the edits that slot aired before?

- Status: **running** since 2026-12-17
- Change: From 2026-12-17 the third Short of each day (08 UTC) alternates a short list and a one-minute true story (data/third_slot.json), every quote verbatim and cited. From 2026-12-29 the slot airs only lists: the true stories are paused (owner, 2026-12-28).
- Why: Growth plan from the owner's Claude Duet chat; owner in the chief chat on 2026-12-16: "Okay, do it". The scout's winners include lists (780k) and true stories (234k).
- Judged by: median day-1 and day-3 views of the third-slot lists (the stories, paused, are shown beside them) against the third posts of the 14 days before
- Stayed past the first seconds: lists 42% (76 of 180 views), the third posts before 29% (553 of 1876 views), stories 27% (20 of 73 views)
- Day 1: third-slot lists and stories median 10 views over 10 Shorts, the third posts before 148 over 11 (0.07x)
  - Judged on the lists: lists 12 over 7, stories 7 over 3 (0.08x)
- Day 3: third-slot lists and stories median 8 views over 8 Shorts, the third posts before 162 over 9 (0.05x)
  - Judged on the lists: lists 9 over 5, stories 7 over 3 (0.06x)
- Ratio: **0.06x** (the third-slot lists over the third posts of the 14 days before, at 3 days; 1.2x or more is a win, 0.85x or less a loss)

### Does a bold new style in the 04 UTC Short (a 12-second loop, words on black, a fast cut, a new narrator, a contrast hook) beat the 00 UTC control, and which style?

- Status: **running** since 2026-12-18
- Change: From 2026-12-18 to 2027-01-05 the second Short of each day (04 UTC) airs a lab style in turn: one_punch, words_on_black, fast_cut, new_voice, contrast (src/style_lab.py). The 00 UTC Short is the control; the 08 UTC lists and true stories are unchanged. A style whose day-3 views beat the control 2x (2+ airings), or any lab Short past 5,000 views, takes the next three lab slots. From 2026-12-27 to 31 that slot airs a sixth style, five_rules: "5 rules ..." lists, each plain rule followed by its verbatim quote; the rotation then goes on. From 2027-01-01 to 05 the slot airs words_on_black (owner, 2026-12-28).
- Why: Owner, in his Claude Duet chat on 2026-12-17: "take some risks and play around with the styles of our shorts dont be afraid to go off thats how we coudl potentially get a outlier video". No Short has passed 1,255 views; the 12-second Oct/Nov Shorts were watched 91-105% of the way, the 31-second explained Shorts 71%.
- Judged by: median day-3 (and day-1) views of each lab style against the same day's first post (00 UTC), per style and pooled
- Stayed past the first seconds: five_rules 49% (78 of 158 views), one_punch 45% (14 of 31 views), 00 UTC control 34% (47 of 140 views), fast_cut 33% (2 of 6 views), words_on_black 24% (33 of 139 views)
- Day 1, all styles: lab median 28 views over 10 Shorts, the same days' first posts 10 (2.67x)
- Day 1, fast_cut: lab median 5 views over 1 Shorts, the same days' first posts 5 (1.0x)
- Day 1, five_rules: lab median 29 views over 5 Shorts, the same days' first posts 23 (1.26x)
- Day 1, one_punch: lab median 25 views over 1 Shorts, the same days' first posts 15 (1.67x)
- Day 1, words_on_black: lab median 60 views over 3 Shorts, the same days' first posts 4 (15.0x)
- Day 3, all styles: lab median 29 views over 8 Shorts, the same days' first posts 10 (2.76x)
- Day 3, fast_cut: lab median 5 views over 1 Shorts, the same days' first posts 5 (1.0x)
- Day 3, five_rules: lab median 29 views over 4 Shorts, the same days' first posts 28 (1.04x)
- Day 3, one_punch: lab median 28 views over 1 Shorts, the same days' first posts 16 (1.75x)
- Day 3, words_on_black: lab median 69 views over 2 Shorts, the same days' first posts 2 (34.5x)
- Aired so far: fast_cut 2, five_rules 5, new_voice 1, one_punch 3, words_on_black 5; next lab slot: words_on_black
- ESCALATED (2x the control, or past 5,000 views): words_on_black: takes the next three lab slots
- Ratio: **2.76x** (the lab Shorts (04 UTC) over the same days' first posts, at 3 days; 1.2x or more is a win, 0.85x or less a loss)

