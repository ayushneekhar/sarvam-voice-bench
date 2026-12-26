"""Day 2 torture probes: broken markup, Indian entities, the wrong language code, long scripts.

`spoken` is what a listener should hear, written out in words. WER compares it with a verbatim
Saaras pass, so a phone number read correctly scores 0% and not 100%. `entities` works as in
catalog.STRESS_PROBES. `symbols` are bits of markup that metrics.TAG_RE does not know, with the
words that give them away. `source` is what Mayura was given, if it wrote the script.

After the live run, `spoken` was changed to spell abbreviations and UPI IDs letter by letter,
because the voice does and that is correct. The forms for the two translated scripts were added.
"""

_CONTACT = (
    "Your OTP is 482910. Do not share it. Call +91 98765 43210 or pay demo@okicici for order "
    "#IND-2026-049."
)
_CONTACT_SPOKEN = (
    "Your O T P is four eight two nine one zero. Do not share it. Call plus nine one nine eight seven "
    "six five four three two one zero or pay D E M O at O K I C I C I for order number I N D two zero "
    "two six zero four nine."
)
_CONTACT_ENTITIES = {
    "482910": ["four eight two nine one zero", "four eight two nine one oh"],
    "+91": ["plus nine one", "plus ninety one"],
    "98765 43210": ["nine eight seven six five four three two one zero",
                    "nine eight seven six five four three two one oh"],
    # With the next word, because one voice added a letter at the end.
    "demo@okicici": ["demo at okicici for", "demo at ok icici for", "d e m o at o k i c i c i for"],
    "IND": ["i n d", "ind"],
    "2026": ["twenty twenty six", "two zero two six", "two thousand twenty six",
             "two thousand and twenty six"],
    "049": ["zero four nine", "oh four nine", "o four nine"],
}  # fmt: skip

# Sent to Mayura as it is, without the tag protection of sarvam.translate().
MAYURA_SOURCE = (
    "<happy> Your UPI payment of ₹1,25,000 is successful. [LAUGH] Your OTP is 482910. Do not share it."
)

TORTURE_PROBES = [
    {
        "id": "case-tags-en",
        "title": "Tags in the wrong case",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "markup",
        "text": "<HAPPY> We got the tickets for Friday. [laugh] Pack your bags tonight. <Whisper> "
        "Do not tell the kids.",
    },
    {
        "id": "malformed-tags-en",
        "title": "Empty and unclosed tags",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "markup",
        "text": "The train leaves at nine. <> Platform two is closed. [] Please check the board. "
        "<happy We should hurry. [LAUGH Bring your coat.",
        "spoken": "The train leaves at nine. Platform two is closed. Please check the board. We "
        "should hurry. Bring your coat.",
        "symbols": {"<>": "less than greater than"},
    },
    {
        "id": "markdown-en",
        "title": "Markdown and HTML from an LLM",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "markup",
        "text": "## Your appointment\n**Important:** please arrive *ten minutes* early. Bring the "
        "<b>original</b> documents.\n- Passport\n- Photo",
        "spoken": "Your appointment. Important: please arrive ten minutes early. Bring the original "
        "documents. Passport. Photo.",
        "symbols": {"##": "hashtag hashtag"},
    },
    {
        "id": "contact-en",
        "title": "OTP, phone, UPI ID and order number",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "indian_entities",
        "text": _CONTACT,
        "spoken": _CONTACT_SPOKEN,
        "entities": _CONTACT_ENTITIES,
    },
    {
        "id": "contact-en-male",
        "title": "Same contact script, male voice",
        "language_code": "en-IN",
        "speaker": "shubh_en_narration_gentle",
        "category": "cross_speaker",
        "text": _CONTACT,
        "spoken": _CONTACT_SPOKEN,
        "entities": _CONTACT_ENTITIES,
    },
    {
        "id": "contact-en-female",
        "title": "Same contact script, second female voice",
        "language_code": "en-IN",
        "speaker": "ishita_enhi_customer_expressive",
        "category": "cross_speaker",
        "text": _CONTACT,
        "spoken": _CONTACT_SPOKEN,
        "entities": _CONTACT_ENTITIES,
    },
    {
        "id": "contact-en-female-repeat",
        "title": "Same contact script and voice, second take",
        "language_code": "en-IN",
        "speaker": "ishita_enhi_customer_expressive",
        "category": "cross_speaker",
        "text": _CONTACT,
        "spoken": _CONTACT_SPOKEN,
        "entities": _CONTACT_ENTITIES,
    },
    {
        "id": "acronyms-en",
        "title": "KYC, PAN, GSTIN, BHK, EMI and paise",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "indian_entities",
        "text": "Complete your KYC, PAN, and GSTIN for your 2 BHK EMI of ₹1,25,000.50 at 12.5%.",
        "spoken": "Complete your K Y C, PAN, and G S T I N for your two B H K E M I of one lakh "
        "twenty five thousand rupees and fifty paise at twelve point five percent.",
        "entities": {
            "KYC": ["kyc", "k y c"],
            "PAN": ["pan", "p a n"],
            "GSTIN": ["gstin", "g s t i n", "gst in", "g s t in"],
            "2 BHK": ["two bhk", "two b h k", "2 bhk", "2 b h k"],
            "EMI": ["emi", "e m i"],
            "₹1,25,000.50": [
                "one lakh twenty five thousand rupees and fifty paise",
                "one lakh twenty five thousand rupees fifty paise",
                "one lakh twenty five thousand point five zero rupees",
                "one lakh twenty five thousand point five rupees",
                "one lakh twenty five thousand point five zero",
            ],
            "12.5%": ["twelve point five percent", "twelve point five per cent"],
        },
    },
    {
        "id": "otp-hi",
        "title": "Hindi · OTP and helpline number",
        "language_code": "hi-IN",
        "speaker": "shubh_hi_stories_mixed",
        "category": "indian_entities",
        "text": "आपका OTP 482910 है। इसे किसी को मत बताना। मदद के लिए 98765 43210 पर कॉल करें।",
        "spoken": "आपका ओ टी पी चार आठ दो नौ एक शून्य है। इसे किसी को मत बताना। मदद के लिए नौ आठ सात छह "
        "पांच चार तीन दो एक शून्य पर कॉल करें।",
        "entities": {
            "482910": ["चार आठ दो नौ एक शून्य", "चार आठ दो नौ एक जीरो", "four eight two nine one zero",
                       "फोर एट टू नाइन वन जीरो"],
            "98765 43210": ["नौ आठ सात छह पांच चार तीन दो एक शून्य", "नौ आठ सात छः पांच चार तीन दो एक शून्य",
                            "नौ आठ सात छह पांच चार तीन दो एक जीरो",
                            "नाइन एट सेवन सिक्स फाइव फोर थ्री टू वन जीरो"],
        },
    },
    {
        "id": "hindi-as-english",
        "title": "Hindi script sent as en-IN",
        "language_code": "en-IN",
        "spoken_language": "hi-IN",
        "speaker": "aparna_en_companion",
        "category": "language_mismatch",
        "text": "<happy> आपका रिफंड मंज़ूर हो गया है। कुल ₹12,450 आपको 3 दिन में मिल जाएंगे। [LAUGH] "
        "क्या मैं और कुछ मदद करूं?",
        "spoken": "आपका रिफंड मंज़ूर हो गया है। कुल बारह हजार चार सौ पचास रुपये आपको तीन दिन में मिल "
        "जाएंगे। क्या मैं और कुछ मदद करूं?",
        "entities": {"₹12,450": ["बारह हजार चार सौ पचास"], "3 दिन": ["तीन दिन"]},
    },
    {
        "id": "english-as-hindi",
        "title": "English script sent as hi-IN",
        "language_code": "hi-IN",
        "spoken_language": "en-IN",
        "speaker": "shubh_hi_stories_mixed",
        "category": "language_mismatch",
        "text": "<happy> Your refund has been approved. A total of ₹12,450 will reach you in 3 days. "
        "[LAUGH] Can I help you with anything else?",
        "spoken": "Your refund has been approved. A total of twelve thousand four hundred fifty rupees "
        "will reach you in three days. Can I help you with anything else?",
        "entities": {
            "₹12,450": ["twelve thousand four hundred fifty", "twelve thousand four hundred and fifty"],
            "3 days": ["three days"],
        },
    },
    {
        "id": "long-en",
        "title": "Long English story, last word is a tag",
        "language_code": "en-IN",
        "speaker": "aditi_en_stories",
        "category": "long_form",
        "text": "<happy> When my grandmother turned eighty, she decided to learn to swim. <fear> The "
        "whole family was worried, and my uncle stood beside the pool with a rope. <whisper> She "
        "told me that she had been practising in secret for a month. <excited> Then she jumped in, "
        "crossed the entire pool, and asked my uncle whether he needed the rope himself. That was "
        "hilarious. [LAUGH]",
    },
    {
        "id": "long-hi",
        "title": "Long Hindi story, last word is a tag",
        "language_code": "hi-IN",
        "speaker": "shubh_hi_stories_mixed",
        "category": "long_form",
        "text": "<happy> जब मेरी दादी अस्सी साल की हुईं, तो उन्होंने तैरना सीखने का फैसला किया। <fear> पूरा "
        "परिवार घबरा गया, और मेरे चाचा रस्सी लेकर तालाब के किनारे खड़े हो गए। <whisper> दादी ने मुझे "
        "बताया कि वह एक महीने से चुपचाप अभ्यास कर रही थीं। <excited> फिर वह पानी में कूदीं, पूरा तालाब "
        "पार किया, और चाचा से पूछा कि रस्सी उन्हें तो नहीं चाहिए। सब लोग हंस पड़े। [LAUGH]",
    },
    {
        "id": "codes-en",
        "title": "Order, ticket and number plate",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "indian_entities",
        "text": "Your order IND-2026-049 has shipped. Your ticket is #TRX-4471. Your cab is MH 12 AB "
        "3407.",
        "spoken": "Your order I N D two zero two six zero four nine has shipped. Your ticket is T R X "
        "four four seven one. Your cab is M H one two A B three four zero seven.",
        "entities": {
            "IND-2026-049": ["i n d two zero two six zero four nine",
                             "i n d twenty twenty six zero four nine"],
            "TRX-4471": ["t r x four four seven one", "t r x forty four seventy one",
                         "t r x double four seven one"],
            "MH 12 AB 3407": ["m h one two a b three four zero seven",
                              "m h twelve a b three four zero seven",
                              "m h twelve a b thirty four zero seven"],
        },
    },
    {
        "id": "mayura-ta",
        "title": "Mayura to Tamil, then spoken",
        "language_code": "ta-IN",
        "speaker": "gokul_ta_narration",
        "category": "translation",
        "text": "உங்களுடைய UPI பணம் ₹1,25,000 வெற்றிகரமாகச் செலுத்தப்பட்டுள்ளது. 482910 என்ற OTP. அதை யாரிடமும் பகிர வேண்டாம்.",
        "source": MAYURA_SOURCE,
        "spoken": "உங்களுடைய யுபிஐ பணம் ஒரு லட்சத்து இருபத்தி ஐந்தாயிரம் ரூபாய் வெற்றிகரமாக "
        "செலுத்தப்பட்டுள்ளது. நான்கு எட்டு இரண்டு ஒன்பது ஒன்று பூஜ்ஜியம் என்ற ஓடிபி. அதை யாரிடமும் பகிர "
        "வேண்டாம்.",
        "entities": {
            "UPI": ["யுபிஐ", "யு பி ஐ"],
            "₹1,25,000": ["ஒரு லட்சத்து இருபத்தி ஐந்தாயிரம்", "ஒரு லட்சத்தி இருபத்தி ஐந்தாயிரம்"],
            "482910": ["நான்கு எட்டு இரண்டு ஒன்பது ஒன்று பூஜ்ஜியம்"],
        },
    },
    {
        "id": "mayura-bn",
        "title": "Mayura to Bengali, then spoken",
        "language_code": "bn-IN",
        "speaker": "roopa_bn_conversational",
        "category": "translation",
        "text": "আপনার UPI পেমেন্ট ₹1,25,000 সফল হয়েছে। আপনার OTP 482910। এটি শেয়ার করবেন না।",
        "source": MAYURA_SOURCE,
        "spoken": "আপনার ইউপিআই পেমেন্ট এক লাখ পঁচিশ হাজার টাকা সফল হয়েছে। আপনার ওটিপি চার আট "
        "দুই নয় এক শূন্য। এটি শেয়ার করবেন না।",
        "entities": {
            "UPI": ["ইউপিআই", "ইউ পি আই"],
            "₹1,25,000": ["এক লাখ পঁচিশ হাজার", "এক লক্ষ পঁচিশ হাজার"],
            "482910": ["চার আট দুই নয় এক শূন্য"],
        },
    },
]
