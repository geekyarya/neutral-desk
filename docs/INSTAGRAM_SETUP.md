# Bakaiti on Instagram: bio and setup

## Bio (150 characters max)
Option 1 (recommended):
```
क्रिकेट की असली बकैती 🏏
दोनों तरफ़ से, बिना फ़िल्टर
रोज़ नए Reels | फ़ैसला आपका 👇
```
Option 2:
```
Babbar ki Bakaiti 🏏 Hindi cricket debates
हर विवाद की दोनों कहानी
New Reels daily | YouTube: @bakaitihindi
```
- Name field: `Bakaiti | Cricket Debates` (searchable: the name field is indexed, the handle is not)
- Category: Sports & Recreation (or Personal blog)
- Link: https://www.youtube.com/@bakaitihindi
- Pinned posts: pick 3 of the best Reels after the first week.

## Automatic posting (Reels) and comment replies
Needs, in this order: a professional (Creator or Business) Instagram account; a Facebook Page linked to it; both in an
unrestricted Meta business portfolio (Neutral-desk, NOT Kiara Mehra Studio); the Meta app "Zero Masala Publisher" in
development mode with the Instagram permissions; a token pasted into the GitHub secret `IG_TOKEN`.
Permissions for the token: instagram_basic, instagram_content_publish, instagram_manage_comments, pages_show_list,
pages_read_engagement, business_management.

Then: set `social.instagram: true` in config.yaml (this enables the Reels workflow's Instagram step) and run the
`replies` workflow by hand with live = false to see the drafted replies. Turn on `comments.live: true` only after the
drafts look right. Start with 2 or 3 Reels a day, not 10: a brand-new account that posts a lot can be limited.
