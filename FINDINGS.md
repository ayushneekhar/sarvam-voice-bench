# Findings: Sarvam's latest TTS model, tested by round trip

Beta tester report, 25 December 2026. Each test synthesizes a tagged script, transcribes the audio with Saaras (`saaras:v4`), and compares the transcript with the script minus its tags. Every number below comes from a saved run.

## Summary

**Supported tags work very well. Unsupported tags are read out loud, and the API says nothing about it.**

| Controlled baseline (11 languages, 1 run each) | Result |
| --- | --- |
| Average WER | **3.3%** |
| Average CER | **1.0%** |
| Tags read out loud | **0** |
| Languages with 0% WER | **6 of 11**: Telugu, Gujarati, Kannada, Malayalam, Marathi, Odia |
| Average TTS latency | 1.58 s |

| # | Severity | Finding |
| --- | --- | --- |
| 1 | High | Unsupported tags are spoken, with no API warning |
| 2 | Medium | Romanized Hinglish scores badly because Saaras writes the Hindi words in Devanagari |
| 3 | Low/Medium | Punjabi spelling variants count as word errors |

**Limits.** The baseline is one run of a 10 to 20 word script per language, so one word moves WER by 5 to 10 points. Round-trip WER mixes TTS errors, ASR errors and spelling differences. No native speakers rated the audio.

## Bug 1 (High): unsupported tags are spoken without a warning

A script with four unsupported tags came back with all four read out loud, and `warnings` was empty. A production app would send this audio to a listener without any sign that something went wrong.

| | |
| --- | --- |
| Script | `<calm> Welcome back, please take a seat. [GASP] The lights went out. [CHUCKLE] <surprised> And then the music started again.` |
| Saaras transcript | "**Less than calm, greater than** welcome back, please take a seat. **H S P**, the lights went out. **Chakale, less than surprised, greater than**, and then the music started again." |
| Leaked tags | 4 of 4: `<calm>`, `[GASP]`, `[CHUCKLE]`, `<surprised>` |
| WER / CER | **87.5%** / 88.4%. All 14 word errors are words from the tags; the 16 script words were all correct |
| API warnings | **None** (`[]`) |
| Language and voice | `en-IN`, `aparna_en_companion` |
| TTS request ID | `20261225_485f357b-c8a9-42c2-9f0b-15244845c7bd` |
| Clip | `backend/data/clips/229cbd283c3b4405a04172e3183948ce.wav` (not in git), or [listen online](https://bulbul.neekhar.dev/api/clips/229cbd283c3b4405a04172e3183948ce.wav) |

- **The brackets are spoken too.** `<calm>` becomes "less than calm greater than". `[GASP]` and `[CHUCKLE]` were garbled ("H S P", "Chakale"), so searching a transcript for the tag word misses them.
- **The API can already warn about tags.** For `<excited>` it returns `'excited' tag was resolved to '<happy>'`. Tags it does not know get no such message.
- **Other tags.** In manual checks the voice also read out `<neutral>`, `<serious>`, `<sarcastic>`, `<cheerful>`, `<gentle>`, `[PAUSE]`, `[SCREAM]` and others. The full list is in `backend/app/catalog.py`. Only the run above is saved with its clip.

**Reproduce** (`pip install sarvamai`; uses paid credits):

```python
import base64, os
from sarvamai import SarvamAI

client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
speech = client.text_to_speech.convert(
    text="<calm> Welcome back, please take a seat. [GASP] The lights went out. "
    "[CHUCKLE] <surprised> And then the music started again.",
    language_code="en-IN",
    speaker="aparna_en_companion",
    model=os.environ["SARVAM_TTS_MODEL"],
    output_audio_codec="wav",
)
audio = base64.b64decode(speech.audios[0])
heard = client.speech_to_text.transcribe(
    file=("clip.wav", audio, "audio/wav"),
    model="saaras:v4", mode="verbatim", language_code="en-IN",
)
print("request: ", speech.request_id)
print("warnings:", speech.warnings)
print("heard:   ", heard.transcript)
```

**Suggested fix.** Never speak text that has the form of a tag but is not a known one. Drop it, or map it to the nearest supported tag, and add an entry to `warnings` either way. An optional strict mode could reject the request with a 400 that lists the supported tags.

## Bug 2 (Medium): romanized Hinglish and Devanagari do not match

People type Hinglish in Latin letters. In `codemix` mode, Saaras writes the Hindi words in Devanagari, so correct speech scores as wrong. Four versions of nearly the same line, all with 0 leaks:

| Script style | WER | Adjusted WER* | Request ID |
| --- | --- | --- | --- |
| Romanized: "aur bhaii, kya scene weekend ka?…" | 45.5% | 33.3% | `20261225_670dde7a-8406-44db-acc5-d3388f63fa79` |
| Romanized, spelling tidied | 43.5% | 33.3% | `20261225_7ea8a365-6a40-40eb-af92-e13787c3e1d4` |
| Devanagari and English: "और भाईईई! क्या scene है weekend का?…" | 20.8% | 12.0% | `20261225_6c8eb43a-7765-40ec-bb4b-db7cccc0e14c` |
| Devanagari and English, another voice | 16.7% | **0.0%** | `20261225_6502b330-c523-4914-aefc-89a3add001b3` |

*Adjusted WER ignores contractions ("we'll" and "we will") and split compounds ("juke box" and "jukebox").

Example: "aur bhaii, kya scene weekend ka" came back as "और भाई, क्या scene weekend का".

This is a scoring problem, not evidence of bad speech. The wording and voices also changed between rows, so the size of the effect is approximate.

**Workaround.** Write Hindi words in Devanagari. Saaras also documents a `translit` mode with Latin output, which we have not tested; Hindi has no single Latin spelling ("bhai", "bhaii"), so some mismatch would remain.

**Suggested fix.** Document which script each mode returns for romanized input, and offer script-independent scoring or a transliteration step for evaluation.

## Bug 3 (Low/Medium): Punjabi spelling variants

Punjabi had the highest baseline WER, **13.3%** (CER 4.1%). The cause is two words of one greeting:

| Script | Saaras |
| --- | --- |
| ਸਤ ਸ੍ਰੀ ਅਕਾਲ | ਸਤਿ ਸ਼੍ਰੀ ਅਕਾਲ |

The other 13 words matched exactly, so the speech was intelligible to the ASR. Both are written forms of the same greeting, and our script uses the less formal ਸਤ, so this is not proof of a fault in the voice. Request ID: `20261225_8b3650ff-3c21-49ad-a2c2-5e4452f7d1e6`.

**Suggested fix.** Publish the spelling conventions Saaras follows for each language, or a normalizer for scoring. CER is the better measure for short Indic scripts until then.

## Developer experience

- **Sarvam 105B: reasoning uses up `max_tokens`.** Reasoning goes into `reasoning_content` but counts towards `max_tokens`. With a budget of 800, our calls always ended before the answer started, leaving `content` empty. Short scripts used up to 1,800 tokens and run diagnoses up to 7,700. We set 10,000 with `reasoning_effort="low"`, and fall back to a JSON schema request, which skips the reasoning. *Suggestion:* a separate reasoning budget, or a clear warning when reasoning consumed all of it.
- **Mayura: no way to protect inline tags.** A translated script must keep `<happy>` and `[LAUGH]` exactly as written. We swap tags for numbered markers (`⟦0⟧`), restore them afterwards, and translate piece by piece if a marker is lost, repeated or moved. *Suggestion:* a `preserve_tags` option, since tagged scripts are the TTS model's own input format.
- **Saaras: 30 second limit on the REST API.** A 500 character script can produce a longer clip. `backend/app/audio.py` splits WAVs at the quietest point before 28 seconds, then we join the transcripts. *Suggestion:* a chunking helper in the SDK, or an error that points to the batch API.

## How the scoring works

- **WER is not capped.** Extra words can push it past 100%. The API returns adjusted WER next to it, never in place of it.
- **Supported tags** count as leaked if their words, or something that sounds like them, occur more often in the transcript than in the script.
- **Unsupported tags** also count as leaked if the transcript has extra words exactly where the tag stood. That is what catches "H S P". An unrelated ASR insertion in that spot would be counted too.
- **Suites are kept apart.** Headline numbers use only the 11 baseline runs. Probe runs and visitor runs are reported separately.
