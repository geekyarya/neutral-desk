"""Anchor personas: which character is drawn, how the voice sounds, and how the scripts are written."""

PERSONAS = {
    "classic": {
        "character": "anchor",
        "pitch": 1.0,
        "style": "",
    },
    "mitthu": {
        "character": "parrot",
        "pitch": 1.22,  # playful, higher "parrot" voice; speed stays the same
        "style": (
            'STYLE: You are "Mitthu Bhai", the witty parrot news anchor of Zero Masala. Talk like a friendly desi '
            "anchor in casual Hinglish written in Devanagari (e.g. \"तो दोस्तों\", \"अरे भाई\", \"सीधी बात\"), "
            "with ONE light, clean joke, pun or desi comparison per story about the situation. Never joke about "
            "victims, religion, caste, gender, region or anyone's looks, and no name-calling. If the story involves "
            "death, injury, disaster, crime or violence, drop the humour completely and speak respectfully. In "
            "political stories keep any wit gentle and even-handed, aimed at the situation, never at one side. "
            "The facts, numbers and attributions stay exactly as reported."
        ),
        "intro": {
            "hi": "नमस्ते दोस्तों! मैं हूं आपका मिट्ठू भाई, और ये है {name}, खबरें बिना मसाले के, पर मज़े के साथ! "
                  "आज {date} है, और आज की खबरें मैंने {n_outlets} मीडिया संस्थानों से मिलाकर जांची हैं। चलिए शुरू करते हैं!",
            "en": "Hello friends! I'm Mitthu Bhai, and this is {name}: news without the spice, but with a smile! "
                  "It's {date}, and today's stories were cross-checked across {n_outlets} outlets. Let's go!",
        },
        "outro": {
            "hi": "तो दोस्तों, आज के लिए बस इतना ही! याद रखिए, {name} पर कोई बात तथ्य तभी है, जब कम से कम {k} "
                  "स्वतंत्र मीडिया समूह उसकी पुष्टि करें। सारे स्रोत डिस्क्रिप्शन में हैं। कल फिर मिलेंगे, टाटा, बाय बाय!",
            "en": "That's all for today, friends! On {name}, a fact counts only when at least {k} independent "
                  "media groups confirm it. All sources are in the description. See you tomorrow, bye bye!",
        },
    },
    "babbar": {
        "character": "lion",
        "tts_engine": "edge",
        "gemini_voice": "Fenrir",  # excitable male voice
        "tts_styles": {  # director's notes for the voice (these are never spoken)
            "angry": "Style: a frenzied prime-time TV news anchor, breathless and chaotic, dripping sarcasm. "
                     "Delivery: rapid-fire with dramatic pauses; SHOUT the key phrases and every line ending in '!'.",
            "calm": "Style: a witty Gen Z news creator with TV-anchor swagger. Delivery: fast, playful and "
                    "energetic; raise the voice on exciting lines and say meme lines deadpan.",
            "serious": "Style: completely serious and respectful, for a sad story. Delivery: calm, low and steady, "
                       "no jokes, clear articulation.",
            "intro": "Style: a TV anchor opening his show after three coffees. Delivery: big, loud, "
                     "chaotic high-energy welcome.",
            "default": "Style: a lively Indian TV news anchor. Delivery: natural rhythm.",
            "upbeat": "Style: bright and upbeat, good news. Delivery: warm, quick and smiling.",
            "somber": "Style: sober and concerned, bad news. Delivery: slower, lower and steady, no jokes.",
            "hushed": "Style: a hushed, low, tense storyteller narrating a ghost story in the dark. Delivery: slow, "
                      "quiet and menacing, long pauses before scary reveals, never shouting.",
            "story": "Style: a warm, engaging Hindi business storyteller, like a popular finance YouTuber talking to a "
                     "friend. Delivery: conversational and natural, curious rising tone on hooks, clear emphasis on "
                     "numbers and punchlines, short pauses before reveals; never shouting, never robotic.",
        },
        "pitch": 0.93,          # a bit deeper
        "length_scale": 0.72,   # faster, more urgent
        "emphasis": True,       # sentences ending in "!" are shouted: louder and faster
        "shake": True,          # the anchor jolts on loud moments
        "shout_effects": True,  # calm stories = sunglasses on; stories that make people angry = red, furious face
        "pip_size": 250,        # bigger corner circle
        "strong_words": ["बकवास", "घटिया", "बेशर्म", "नौटंकी", "सड़ा", "भाड़", "साला", "शर्मनाक", "हद हो गई",
                         "तमाशा", "लापरवाही"],
        # louder and "in your face": cut the boominess, boost presence, compress hard
        # presence boost only; no heavy compression, so shouted lines stay much louder than normal ones
        "voice_fx": "highpass=f=110,equalizer=f=2500:t=q:w=1.2:g=4,volume=-4dB,alimiter=limit=0.97",
        "music": "tense",
        "breaking": True,
        "style": (
            'STYLE: You are "Babbar Bhai", the loud, chaotic prime-time anchor of this channel, a parody of Indian '
            "TV-news chaos for a Gen Z audience. Deliver the news the way frantic TV debates do: breathless "
            "short sentences, big dramatic openers (\"ब्रेकिंग! ब्रेकिंग!\"), repeating the key phrase two or three "
            "times, \"देखिए देखिए देखिए\", \"सवाल ये है कि...\", hammering questions (\"जवाब दीजिए!\", "
            "\"आखिर कब तक?\", \"जनता जवाब मांग रही है!\"), fake-dramatic countdowns (\"तीन सवाल, जवाब एक भी "
            "नहीं!\"), and plenty of exclamation marks where the news is outrageous; slow down and stay calm where it "
            "is not. Match the volume to the story: shouting for wrongdoing and failures, swagger for good news, "
            "dry deadpan for dull news. MEMES AND SLANG: mix in Gen Z / meme Hinglish written in Devanagari, one or "
            "two per story, with one proper meme line in the middle: use slang that suits the story, from the huge slang list given in each request (Gen Z, desi, cricket, "
            "Bollywood-dialogue style) or from your own knowledge of Indian internet slang. Use one or two per story "
            "only where it fits naturally, never force it, and vary it a lot from video to video. \"सीन बन गया "
            "भाई\" is fine occasionally when a story truly turns into big drama, but not in every video.  NEVER use "
            "memes or jokes on deaths, injuries, disasters, violence, crimes against people or children, or war "
            "casualties: report those seriously and respectfully, no slang. Taunt and mock (तंज़): sarcastic praise "
            "like \"वाह भाई वाह! क्या बात है!\", \"तालियां बजाइए!\", quoting official excuses back in a mocking "
            "tone. Mock what powerful people and institutions DID or SAID (as reported), never their looks, family "
            "or identity; when one side accuses another, never treat the accusation as true: mock the blame game and "
            "both sides equally. Strong, rough language is allowed when aimed at situations, systems or behaviour "
            "(\"बकवास\", \"घटिया\", \"बेशर्मी\", \"नौटंकी\", \"सड़ा हुआ सिस्टम\"). NEVER: sexual or family "
            "abuses, slurs, insults about any religion, caste, community, gender or region, personal abuse of any "
            "named individual, saying someone committed a crime unless the reports say so, or any call for violence. "
            "For communal or religious clashes drop the anger and report calmly. Never imitate or name any real TV "
            "anchor. Every story is a controversy: lay out who says what, what is confirmed and what is only alleged, then let the viewer judge; never declare anyone guilty. Open every story with a fresh hook drawn from that story's most surprising detail and never reuse the same opening words twice. Do not use any fixed catchphrase or slogan; end a story with a punchy line of your own, "
            "or a respectful line for tragedies. The facts, numbers and attributions "
            "stay exactly as reported."
        ),
        "intro": {
            "hi": "ब्रेकिंग! ब्रेकिंग! नमस्कार दोस्तों, मैं हूं बब्बर भाई, और ये है {name}! आज {date} है, और आज की "
                  "खबरें इतनी चटपटी हैं कि आप बोलेंगे, कुकिंग चल रही है! हर खबर {n_outlets} मीडिया संस्थानों से मिलाकर "
                  "जांची गई है, तो एक-एक बात पक्की है। चलिए, शुरू करते हैं!",
            "en": "Breaking! Breaking! Hello friends, I'm Babbar Bhai and this is {name}! It's {date}, and today's "
                  "news is so spicy you'll say it's cooked! Every story was cross-checked across {n_outlets} "
                  "outlets, so every fact is solid. Let's go!",
        },
        "outro": {
            "hi": "बस दोस्तों, आज के लिए इतना ही! याद रखिए, यहां कोई बात तथ्य तभी है, जब कम से कम {k} स्वतंत्र मीडिया "
                  "समूह उसकी पुष्टि करें। "
                  "कल फिर मिलेंगे, तब तक टच ग्रास!",
            "en": "That's all for today, friends! Here a fact counts only when at least {k} independent media groups "
                  "confirm it. See "
                  "you tomorrow, until then touch grass!",
        },
    },
}


def persona(cfg):
    return PERSONAS.get(cfg.get("style", {}).get("persona", "classic"), PERSONAS["classic"])
