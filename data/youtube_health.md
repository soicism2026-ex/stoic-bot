# YouTube health: the Dec 16 reach cut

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
