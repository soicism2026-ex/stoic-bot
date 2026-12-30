# YouTube health: the Dec 16 reach cut

## Update 2026-12-30: the Shorts feed is back to its mid-December level

- Views from the Shorts feed: 120 on Dec 23, 23 on Dec 24, 13 on Dec 25, then 114, 128 and 91 on Dec 26, 27 and 28. Dec 11, 12 and 15 had 133, 139 and 130. All views: 147, 164 and 142 a day on Dec 26-28.
- So the outage window in data/outages.json (Dec 16-22) stands. It is still well under Dec 13 and 14 (528 and 341 from the feed).
- YouTube search sent 50 views on Dec 28, the most of any day since at least Dec 9 (10-33 before).

## Update 2026-12-26: it was YouTube's own Shorts outage, not a limit on the channel

- **No strikes.** The owner opened YouTube Studio > Account status on Dec 26: Copyright strikes: None. Community Guidelines strikes: None.
- **YouTube confirmed a platform problem.** On Dec 21 it said creators were seeing "zero views", "sudden drops in views and impressions" on Shorts and that "our teams are actively working on a fix" ([Storyboard18](https://www.storyboard18.com/digital/youtube-investigating-technical-glitch-affecting-shorts-view-counts-ws-l-117167.htm)). Its support thread is now titled "[FIXED] YouTube Shorts show 0 views or sudden drop in views" ([YouTube Community](https://support.google.com/youtube/thread/482113939); only the title could be read from here).
- **Our numbers fit it.** Views from the Shorts feed: 130 on Dec 15, 4 on Dec 16, near zero to Dec 21, then 27 on Dec 22 and 123 on Dec 23. Recent Shorts are still uneven (0 to 58 views on Dec 24-26), so it is coming back, not back.
- **The Dec 20 reading below was wrong** in pointing to a strike, a warning or a "repetitive content" flag. The numbers in it stand.
- **Shorts that aired Dec 16-22 say nothing about what works.** They are left out of every test (data/outages.json).

## The first check, 2026-12-20

_Checked 2026-12-20 03:08 UTC with `scripts/yt_health.py` (workflow `youtube-health.yml`, the bot's own credentials)._

## What YouTube says

- **Every upload from Dec 12 to Dec 20 is fine on paper:** public, processed, no failure or rejection reason, not made for kids (YouTube's flag and ours), no region block.
- **The channel:** public, linked, long uploads allowed, not monetized. The API shows no strike or restriction, but it cannot show them at all.
- **The numbers are real, not frozen.** Analytics API daily views: Dec 13 553, Dec 14 367, Dec 15 140, Dec 16 **16**, Dec 17 **17**.
- **The Shorts feed stopped serving the channel overnight:** 130 views from it on Dec 15, then **4** on Dec 16 and 10 on Dec 17. Search stayed at 7-12 a day. The old Shorts lost their feed views too, so this is channel-wide.
- **Nothing the bot did that week explains it:** the normal three posts a day, with no re-uploads and no mass edits. The prune step did not run.

## What only the owner can check (YouTube Studio, on the channel's Google account)

1. Settings > Channel > Feature eligibility: is there a strike or a warning?
2. The bell and the Dashboard: is there a notice about spam, deceptive practices, or repetitive or inauthentic content?
3. Content > Shorts: what does the Restrictions column say for the Dec 15-20 Shorts?
4. Analytics > Content > Shorts: did "Shown in feed" fall to near zero on Dec 16?
5. The channel's email inbox: any YouTube messages from Dec 15-16?

## Side issue

The Anthropic key has been out of credit since at least Dec 19, so the visual QA reviewer is off.
