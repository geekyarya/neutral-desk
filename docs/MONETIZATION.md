# Only Masala: monetisation checklist

Based on YouTube's own pages (support.google.com/youtube/answer/72851 and /1311392). Re-read them before applying.

## Thresholds
- 1,000 subscribers **and** 4,000 public watch hours (12 months) **or** 10 million Shorts views (90 days).
- No active Community Guidelines strike, 2-Step Verification on the Google account, an AdSense account.
- From 1 Feb 2027 the partner terms are updated: accept them in Studio before 31 Jan 2027.
- Reviewers check the **whole channel**: main theme, most viewed and newest videos, biggest watch-time share, titles, thumbnails, descriptions and the About text. Review takes about a month. If rejected: appeal within 21 days, or fix and re-apply after 30 days (90 days after a second rejection).

## What gets channels rejected, and what this repo does about it
| Risk | What reviewers look for | What we do |
|---|---|---|
| Inauthentic / templated content | Interchangeable videos, slideshows with thin narration, mass production | Each long video has its own angle, chapters and a question; titles are chosen per story; Shorts are cut from different chapters. Keep upload volume modest and varied. |
| Reused content | Reading out news text, compilations, clips without commentary | Scripts are our own commentary with both sides; photos are credited open-licence images; no copied video. |
| Misleading metadata | Title or thumbnail promising what the video does not say | `newsdesk/policy.py` blocks an upload when title/thumbnail words are missing from the script, or the title nearly duplicates a recent one. |
| Thin content | Very short or empty videos | The guard blocks long videos under 300 narrated words. |
| Unattributed claims / harassment | Personal attacks, false accusations about real people | Prompts demand attribution, both sides, no verdicts. Descriptions say it is analysis and opinion. |
| Synthetic voice and AI help not disclosed | Viewer deception | Description footer states AI assistance and a synthetic voice. |
| Copyright | Third-party footage, music, photos | Only CC / Pixabay images with credits; no third-party audio or video clips. |

## Manual steps in YouTube Studio (we cannot do these)
1. Customisation > Basic info: write a clear About text (what the channel is, language, what you publish, that scripts are AI-assisted and photos credited) and add a contact email.
2. Set the channel's country, add a banner and profile picture.
3. Make sure no video is set "made for kids".
4. Keep Studio > Content free of copyright claims; remove any video with a claim.
5. Do not delete videos or make big changes during a pending review.
6. Do not buy or trade views, subscribers or comments.

## Honest note
At about 22k Shorts views a month the channel is far from either threshold. Quality matters for the review, but views and watch hours are the gate.
