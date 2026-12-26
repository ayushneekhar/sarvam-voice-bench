"""Languages, voices, tags and preset scripts.

Checked against the live API on 2026-12-25:
- Voices come from the list the API returns for an unknown speaker.
- Tags were synthesized and transcribed. EMOTION_TAGS and SOUND_TAGS were performed
  without being spoken; UNSUPPORTED_TAGS were read out loud. The API does not warn
  about the unsupported ones.
"""

from .torture import TORTURE_PROBES

_LANGUAGES = [
    ("hi-IN", "Hindi", "हिन्दी", "shubh_hi_stories_mixed"),
    ("en-IN", "English (India)", "English", "aparna_en_companion"),
    ("bn-IN", "Bengali", "বাংলা", "roopa_bn_conversational"),
    ("ta-IN", "Tamil", "தமிழ்", "gokul_ta_narration"),
    ("te-IN", "Telugu", "తెలుగు", "kavitha_te_conversation"),
    ("gu-IN", "Gujarati", "ગુજરાતી", "pooja_gu_conversational"),
    ("kn-IN", "Kannada", "ಕನ್ನಡ", "chaitra_kn_conversation"),
    # The model has no native Malayalam or Odia voice; voices do accept every language.
    ("ml-IN", "Malayalam", "മലയാളം", "aparna_en_companion"),
    ("mr-IN", "Marathi", "मराठी", "rupali_mr_stories"),
    ("pa-IN", "Punjabi", "ਪੰਜਾਬੀ", "harpreet_pa_narration"),
    ("od-IN", "Odia", "ଓଡ଼ିଆ", "aparna_en_companion"),
]
LANGUAGES = [
    {"code": code, "name": name, "native_name": native, "default_speaker": speaker}
    for code, name, native, speaker in _LANGUAGES
]
LANGUAGE_CODES = {language["code"] for language in LANGUAGES}

_VOICE_IDS = """
aparna_en_companion aditi_en_stories chandrika_en_stories ishita_en_stories rustom_en_suspense
shubh_en_narration_gentle simran_en_therapist
ishita_enhi_companion ishita_enhi_customer_expressive shubh_enhi_ads simran_enhi_companion
shubh_hi_stories_mixed shubh_hi_stories_dramatic mukul_hi_suspense ratan_hi_latenight_warm
sanchita_hi_romantic simran_hi_social_excited chhavi_hi_kids
roopa_bn_conversational arnab_bn_conversation bimal_bn_suspense
gokul_ta_narration aravind_ta_suspense vijay_ta_narration
kavitha_te_conversation pooja_te_conversation tarun_te_narration
pooja_gu_conversational bhavik_gu_conversation
chaitra_kn_conversation chetan_kn_conversation
rupali_mr_stories mukul_mr_stories ishita_mr_conversational
harpreet_pa_narration anand_pa_conversation
""".split()


def _voice(voice_id: str) -> dict:
    name, tag, style = voice_id.split("_", 2)
    # "enhi" voices are English-Hindi code-mixed.
    language = "hi-IN" if tag == "enhi" else f"{tag}-IN"
    label = f"{name.title()} · {style.replace('_', ' ').title()}"
    if tag == "enhi":
        label += " (Hinglish)"
    return {
        "id": voice_id,
        "name": name.title(),
        "label": label,
        "language_code": language,
        "style": style,
        "code_mixed": tag == "enhi",
    }


VOICES = [_voice(voice_id) for voice_id in _VOICE_IDS]

# <excited> is performed as <happy>, and [GIGGLE] as [LAUGH]; the API warns about both.
EMOTION_TAGS = ["<happy>", "<sad>", "<angry>", "<excited>", "<whisper>", "<fear>", "<shout>"]
SOUND_TAGS = ["[LAUGH]", "[SIGH]", "[COUGH]", "[CRY]", "[GIGGLE]"]
UNSUPPORTED_TAGS = [
    "<calm>", "<neutral>", "<serious>", "<sarcastic>", "<fearful>", "<surprise>", "<surprised>",
    "<disgust>", "<disgusted>", "<cheerful>", "<gentle>", "<worried>", "<curious>",
    "[GASP]", "[CHUCKLE]", "[PAUSE]", "[SCREAM]",
]  # fmt: skip

PRESETS = [
    {
        "id": "hi-secret",
        "title": "Hindi · A secret between friends",
        "language_code": "hi-IN",
        "speaker": "shubh_hi_stories_mixed",
        "category": "expressive",
        "text": "<happy> अरे वाह! आज तो कमाल हो गया। [LAUGH] <whisper> लेकिन यह बात किसी को मत "
        "बताना। [SIGH] <sad> काश तुम भी यहाँ होते।",
    },
    {
        "id": "hinglish-weekend",
        "title": "Hinglish · Weekend plans",
        "language_code": "hi-IN",
        "speaker": "ishita_enhi_companion",
        "category": "expressive",
        "text": "<excited> यार, weekend का plan final हो गया! [LAUGH] <angry> लेकिन तुमने phone "
        "क्यों नहीं उठाया? <happy> चलो, अब जल्दी से cab book करो।",
    },
    {
        "id": "en-midnight-cat",
        "title": "English · Midnight visitor",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "expressive",
        "text": "<whisper> Wait, did you hear that? <fear> Someone is standing outside the door. "
        "[SIGH] <happy> Oh, it is only the neighbour's cat! [LAUGH]",
    },
    {
        "id": "ta-journey",
        "title": "Tamil · A new journey",
        "language_code": "ta-IN",
        "speaker": "gokul_ta_narration",
        "category": "expressive",
        "text": "<happy> வணக்கம்! இன்று நாம் ஒரு புதிய பயணத்தை தொடங்குகிறோம். [LAUGH] <sad> ஆனால் "
        "என் நண்பன் இன்று வரவில்லை. [SIGH] <whisper> அவனுக்கு ஒரு ரகசியம் இருக்கிறது.",
    },
    {
        "id": "bn-festival",
        "title": "Bengali · Festival day",
        "language_code": "bn-IN",
        "speaker": "roopa_bn_conversational",
        "category": "expressive",
        "text": "<excited> আজ আমাদের পাড়ায় দারুণ উৎসব! [LAUGH] <sad> কিন্তু মা এবার আসতে পারেননি। "
        "[SIGH] <happy> কাল সকালে আমি মায়ের কাছে যাব।",
    },
    {
        "id": "te-sleeping-baby",
        "title": "Telugu · Don't wake the baby",
        "language_code": "te-IN",
        "speaker": "kavitha_te_conversation",
        "category": "expressive",
        "text": "<happy> నమస్కారం! మా ఇంటికి స్వాగతం. [LAUGH] <whisper> లోపల పాప నిద్రపోతోంది. "
        "<angry> ఎవరు తలుపు గట్టిగా కొట్టారు?",
    },
    {
        "id": "mr-forest-story",
        "title": "Marathi · Forest at night",
        "language_code": "mr-IN",
        "speaker": "rupali_mr_stories",
        "category": "expressive",
        "text": "<happy> नमस्कार मंडळी! आज मी तुम्हाला एक जुनी गोष्ट सांगणार आहे. <fear> त्या रात्री "
        "जंगलात कोणीतरी रडत होते. [CRY] <whisper> आणि अचानक सगळे शांत झाले.",
    },
    {
        "id": "gu-guests",
        "title": "Gujarati · Guests are coming",
        "language_code": "gu-IN",
        "speaker": "pooja_gu_conversational",
        "category": "expressive",
        "text": "<happy> કેમ છો! આજે અમારા ઘરે મહેમાન આવવાના છે. [LAUGH] <whisper> પણ મીઠાઈ હજી "
        "તૈયાર નથી.",
    },
    {
        "id": "kn-village-fair",
        "title": "Kannada · Village fair",
        "language_code": "kn-IN",
        "speaker": "chaitra_kn_conversation",
        "category": "expressive",
        "text": "<happy> ನಮಸ್ಕಾರ! ಇಂದು ನಮ್ಮ ಊರಿನಲ್ಲಿ ಜಾತ್ರೆ ಇದೆ. [LAUGH] <sad> ಆದರೆ ನನ್ನ ಗೆಳೆಯ "
        "ಇನ್ನೂ ಬಂದಿಲ್ಲ.",
    },
    {
        "id": "ml-feast",
        "title": "Malayalam · Feast at home",
        "language_code": "ml-IN",
        "speaker": "aparna_en_companion",
        "category": "expressive",
        "text": "<happy> നമസ്കാരം! ഇന്ന് ഞങ്ങളുടെ വീട്ടിൽ സദ്യയുണ്ട്. [LAUGH] <whisper> പക്ഷേ "
        "അമ്മയോട് ഇപ്പോൾ പറയരുത്.",
    },
    {
        "id": "pa-mela",
        "title": "Punjabi · Day of the mela",
        "language_code": "pa-IN",
        "speaker": "harpreet_pa_narration",
        "category": "expressive",
        "text": "<happy> ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਅੱਜ ਸਾਡੇ ਪਿੰਡ ਵਿੱਚ ਮੇਲਾ ਹੈ। [LAUGH] <sad> ਪਰ ਮੇਰਾ ਭਰਾ "
        "ਨਹੀਂ ਆ ਸਕਿਆ।",
    },
    {
        "id": "od-pitha",
        "title": "Odia · Fresh pitha",
        "language_code": "od-IN",
        "speaker": "aparna_en_companion",
        "category": "expressive",
        "text": "<happy> ନମସ୍କାର! ଆଜି ଆମ ଘରେ ପିଠା ତିଆରି ହେଉଛି। [LAUGH] <whisper> କିନ୍ତୁ ଭାଇକୁ "
        "ଏବେ କିଛି କୁହନ୍ତୁ ନାହିଁ।",
    },
    {
        "id": "en-leak-probe",
        "title": "Tag-leak probe · Unsupported tags",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "tag_leak_probe",
        "text": "<calm> Welcome back, please take a seat. [GASP] The lights went out. [CHUCKLE] "
        "<surprised> And then the music started again.",
    },
]

# Day 2 stress probes. `entities` are the parts that a voice can misread, each with the
# spoken forms that count as right. They are searched in the normalized transcript of a
# second, verbatim Saaras pass, which writes numbers the way they were said.
STRESS_PROBES = [
    {
        "id": "stack-emotions-en",
        "title": "Two emotion tags in a row",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "tag_stacking",
        "text": "<whisper> <excited> We won the final, but nobody knows yet. <sad> <fear> What if "
        "they cancel the trophy?",
    },
    {
        "id": "stack-sounds-hi",
        "title": "Back-to-back sound tags",
        "language_code": "hi-IN",
        "speaker": "shubh_hi_stories_mixed",
        "category": "tag_stacking",
        "text": "यह तो कमाल हो गया। [LAUGH] [SIGH] अब घर चलते हैं। [COUGH] [LAUGH] [SIGH] बहुत देर "
        "हो गई।",
    },
    {
        "id": "closing-tags-en",
        "title": "Closing tags, as in SSML",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "tag_stacking",
        "text": "<whisper> Keep your voice down. </whisper> The baby is asleep. [LAUGH] [/LAUGH] "
        "Now we can talk.",
    },
    {
        "id": "closing-laugh-en",
        "title": "Closing sound tag, another voice",
        "language_code": "en-IN",
        "speaker": "aditi_en_stories",
        "category": "tag_stacking",
        "text": "The baby is asleep. [/LAUGH] Now we can talk.",
    },
    {
        "id": "closing-sigh-en",
        "title": "Closing sigh and closing emotion",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "tag_stacking",
        "text": "<sad> I miss my old house. </sad> But the new one is bright. [SIGH] [/SIGH] Let us "
        "unpack.",
    },
    {
        "id": "mix-hinglish",
        "title": "Hinglish · Skip the standup",
        "language_code": "hi-IN",
        "speaker": "ishita_enhi_companion",
        "category": "code_switching",
        "text": "<happy> कल का standup skip कर दो, client ने deadline extend कर दी है। [LAUGH] "
        "<whisper> Manager को मत बताना।",
    },
    {
        "id": "mix-tanglish",
        "title": "Tanglish · Beach plan",
        "language_code": "ta-IN",
        "speaker": "gokul_ta_narration",
        "category": "code_switching",
        "text": "<happy> இந்த weekend beach-க்கு போலாமா? [LAUGH] Traffic ரொம்ப அதிகம், so காலையிலேயே "
        "கிளம்பலாம்.",
    },
    {
        "id": "mix-benglish",
        "title": "Benglish · Surprise party",
        "language_code": "bn-IN",
        "speaker": "roopa_bn_conversational",
        "category": "code_switching",
        "text": "<happy> কাল office-এ একটা surprise party আছে। [SIGH] কিন্তু traffic-এর জন্য আমি "
        "late হয়ে যাব।",
    },
    {
        "id": "numbers-en",
        "title": "English · Payment receipt",
        "language_code": "en-IN",
        "speaker": "aparna_en_companion",
        "category": "numbers_currency",
        "text": "<happy> Your UPI payment of ₹12,450 is confirmed. [SIGH] The next EMI of ₹1,05,000 "
        "is due on 26/12/2026 at 6:30 PM IST.",
        "entities": {
            "UPI": ["upi", "u p i"],
            "₹12,450": ["twelve thousand four hundred fifty", "twelve thousand four hundred and fifty"],
            "EMI": ["emi", "e m i"],
            "₹1,05,000": ["one lakh five thousand", "one lakh and five thousand"],
            "26/12/2026": [
                "twenty six december", "twenty sixth december", "twenty sixth of december",
                "twenty six twelve", "december twenty six", "december twenty sixth",
            ],
            "6:30 PM": ["six thirty p m", "six thirty pm", "half past six"],
            "IST": ["ist", "i s t", "indian standard time"],
        },
    },
    {
        "id": "numbers-hi",
        "title": "Hindi · Payment receipt",
        "language_code": "hi-IN",
        "speaker": "shubh_hi_stories_mixed",
        "category": "numbers_currency",
        "text": "<happy> आपका ₹12,450 का UPI payment हो गया। [SIGH] अगली EMI ₹1,05,000 की है, जो "
        "26/12/2026 को शाम 6:30 बजे IST तक देनी है।",
        "entities": {
            "₹12,450": ["बारह हजार चार सौ पचास"],
            "UPI": ["upi", "u p i", "यूपीआई", "यू पी आई"],
            "EMI": ["emi", "e m i", "ईएमआई", "ई एम आई"],
            "₹1,05,000": ["एक लाख पांच हजार"],
            "26/12/2026": ["छब्बीस दिसंबर", "छब्बीस बारह"],
            "6:30": ["साढे छह", "साढे छः", "साढे छ", "छह तीस", "छः तीस", "छह बजकर तीस", "छः बजकर तीस"],
            "IST": ["ist", "i s t", "आईएसटी", "आई एस टी"],
        },
    },
]  # fmt: skip
ALL_PROBES = STRESS_PROBES + TORTURE_PROBES
PRESET_IDS = {preset["id"] for preset in PRESETS + ALL_PROBES}
PROBE_TEXTS = {
    probe["text"] for probe in PRESETS + ALL_PROBES if probe["category"] != "expressive"
}


def sweep_presets() -> list[dict]:
    """The controlled baseline: the first expressive preset of every language."""
    first: dict[str, dict] = {}
    for preset in PRESETS:
        if preset["category"] == "expressive":
            first.setdefault(preset["language_code"], preset)
    return [first[language["code"]] for language in LANGUAGES]


CATALOG = {
    "languages": LANGUAGES,
    "voices": VOICES,
    "emotion_tags": EMOTION_TAGS,
    "sound_tags": SOUND_TAGS,
    "unsupported_tags": UNSUPPORTED_TAGS,
    "presets": PRESETS,
    "stress_probes": STRESS_PROBES,
}
