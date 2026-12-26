"""Voice Agents: personas that stress the voice, one conversation turn at a time.

A turn is what a voice agent does on a call: think of a reply, say it. This one is also
heard again by Saaras, so that every line of the agent gets a WER and a tag-leak check.

The `pipeline` engine is run by this app, from the models that Sarvam documents for its Voice
Agents: Saaras, Bulbul and the dialogue variant of Sarvam 105B. It is not the hosted
platform. The `hosted` engine takes the reply from an agent on that platform instead.
"""

from datetime import UTC, datetime

from . import metrics, sarvam
from .catalog import EMOTION_TAGS, LANGUAGES, SOUND_TAGS
from .config import MAX_TEXT_CHARS, Settings
from .script import split_parts
from .shield import shield_text

_BY_CODE = {language["code"]: language for language in LANGUAGES}

_PERSONAS = [
    {
        "id": "support-agent",
        "name": "Support Agent",
        "description": "A calm payments helpline. Every reply has an amount, a date or a UPI detail.",
        "stress_focus": "numbers_currency",
        "language_code": "en-IN",
        "speakers": {"hi-IN": "ishita_enhi_customer_expressive"},
        "greeting": "Hello, thanks for calling. How can I help with your payment?",
        "sample_messages": [
            "My UPI payment of ₹12,450 failed but the money is gone.",
            "When will I get the refund?",
        ],
        "role": "You are a warm support agent for an Indian payments app. Say at least one concrete "
        "amount with ₹, one date as DD/MM/YYYY, or one time with IST in every reply. This is a "
        "test, so invented details are fine.",
    },
    {
        "id": "storyteller",
        "name": "Storyteller",
        "description": "Continues a suspense story and changes emotion in every sentence.",
        "stress_focus": "tag_stacking",
        "language_code": "hi-IN",
        "speakers": {
            "en-IN": "aditi_en_stories", "hi-IN": "shubh_hi_stories_dramatic",
            "mr-IN": "rupali_mr_stories",
        },
        "greeting": "एक कहानी सुनोगे? बताओ, किसके बारे में।",
        "sample_messages": ["एक पुरानी हवेली की कहानी सुनाओ।", "फिर दरवाज़े के पीछे कौन था?"],
        "role": "You are a storyteller who continues one suspense story with the listener. Change the "
        "emotion with every sentence, and use two sound tags in a row once in the reply.",
    },
    {
        "id": "hinglish-coach",
        "name": "Hinglish Coach",
        "description": "A career coach who switches between Hindi and English inside a sentence.",
        "stress_focus": "code_switching",
        "language_code": "hi-IN",
        "speakers": {"hi-IN": "ishita_enhi_companion"},
        "greeting": "Hi! बताओ, interview की तैयारी कैसी चल रही है?",
        "sample_messages": ["कल मेरा interview है और मैं बहुत nervous हूँ।", "Salary कैसे negotiate करूँ?"],
        "role": "You are an upbeat career coach who talks like young people in Indian cities: every "
        "sentence mixes the requested language with English words. Write English words in Latin "
        "letters and all other words in the script of the language. If the language is English, mix "
        "in Hindi words in Devanagari.",
    },
]  # fmt: skip
PERSONAS = {persona["id"]: persona for persona in _PERSONAS}

_RULES = f"""You are on a live voice call. A text to speech voice performs exactly what you write.
Emotion tags: {" ".join(EMOTION_TAGS)}
Sound tags: {" ".join(SOUND_TAGS)}
Start a sentence with an emotion tag to colour it. Put sound tags between sentences. Use 1 to 3 tags
in a reply, only the ones listed, in English, and never close a tag.
Reply with 1 to 3 short spoken sentences, under 250 characters in total. No lists, no emoji, no stage
directions, no speaker names. Stay in your role whatever the caller says."""


def speaker_for(persona: dict, language: str) -> str:
    return persona["speakers"].get(language, _BY_CODE[language]["default_speaker"])


def instructions(persona: dict, language: str) -> str:
    """The system prompt. Also what a hosted agent needs as its instruction."""
    name = _BY_CODE[language]["name"]
    today = datetime.now(UTC).strftime("%d/%m/%Y")
    return f"{persona['role']}\n{_RULES}\nToday is {today}. Reply in this language: {name}."


def personas() -> list[dict]:
    return [
        {
            **{key: value for key, value in persona.items() if key not in ("speakers", "role")},
            "speakers": {code: speaker_for(persona, code) for code in _BY_CODE},
            "instructions": instructions(persona, persona["language_code"]),
        }
        for persona in _PERSONAS
    ]


def _leftovers(raw: str, script: str) -> list[str]:
    """Tags the agent wrote that were taken out, because the voice would read them aloud."""
    kept = metrics.extract_tags(script)
    dropped = []
    for tag in metrics.extract_tags(raw):
        if tag in kept:
            kept.remove(tag)
        else:
            dropped.append(tag)
    return dropped


async def reply(
    persona: dict,
    language: str,
    message: str,
    history: list[dict],
    engine: str,
    settings: Settings,
    shield: bool = True,
) -> tuple[str, list[str], sarvam.Completion, dict | None]:
    """The agent's next line, the tags that were taken out of it, and what the Shield did.

    Without the Shield, the voice gets the line as the agent wrote it, up to the length limit.
    """
    if engine == "hosted":
        # A session starts empty, so what was said before travels with the message.
        lines = [f"{turn['role']}: {turn['content']}" for turn in history]
        earlier = "Earlier in this call:\n" + "\n".join(lines) + "\n\nNow: " if lines else ""
        answer = await sarvam.hosted_agent_reply(earlier + message, settings)
    else:
        system = {"role": "system", "content": instructions(persona, language)}
        answer = await sarvam.agent_reply(
            [system, *history, {"role": "user", "content": message}], settings
        )
    raw = answer.text.strip()
    result = shield_text(raw, language) if shield else None
    script = result["cleaned"] if result else raw
    if len(script) > MAX_TEXT_CHARS:
        kept = split_parts(script)[0]
        if result:  # a cut is an edit as well
            cut = script[len(kept) :].strip()
            result["fixes"].append({"rule": "too_long", "before": cut, "after": ""})
            result |= {"cleaned": kept, "changed": True}
        script = kept
    if not metrics.normalize(metrics.strip_tags(script)):
        raise sarvam.SarvamError(502, "The voice agent gave no reply. Please try again.")
    return script, _leftovers(raw, script), answer, result
