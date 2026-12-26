# Findings: Sarvam's latest TTS model, tested by round trip

Beta tester report, 25 and 26 December 2026. Each test synthesizes a tagged script, transcribes the audio with Saaras (`saaras:v4`), and compares the transcript with the script minus its tags. Every number below comes from a saved run.

## Summary

**Supported tags, mixed-script code-switching, and Indian amounts and dates work very well. Unsupported tags and closing sound tags are read out loud, and the API says nothing about it.**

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
| 4 | High | Day 2: closing sound tags such as `[/LAUGH]` are spoken, with no API warning |
| 5 | Medium | Day 2: Saaras writes Hindi numbers as digits but often leaves English ones as words |
| 6 | Low | Day 2: of two emotion tags in a row, only the last one counts |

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

## Day 2: stress probes (26 December 2026)

Ten new scripts for tag stacking, code-switching and numbers, plus four voice agent turns. Each probe was transcribed twice: once for the score, and once in Saaras' `verbatim` mode, which writes numbers the way they were said. The scripts are `STRESS_PROBES` in `backend/app/catalog.py`, and `GET /api/findings/matrix` serves the results.

| Probe | WER | Adjusted WER | Leaks | API warnings | TTS request ID |
| --- | --- | --- | --- | --- | --- |
| Two emotion tags in a row (`stack-emotions-en`) | 0.0% | 0.0% | 0 | 3 | `20261226_4574483c-fa1b-4584-a6c7-9331a112ab93` |
| Back-to-back sound tags (`stack-sounds-hi`) | 7.7% | 7.7% | 0 | 0 | `20261226_c682f0ec-9524-44a6-a640-0ff1043f88ad` |
| Closing tags, as in SSML (`closing-tags-en`) | 16.7% | 16.7% | `[/LAUGH]` | 0 | `20261226_8e36b7cf-bac6-4d4b-a960-c0725faf9a83` |
| Closing sound tag, another voice (`closing-laugh-en`) | 25.0% | 25.0% | `[/LAUGH]` | 0 | `20261226_a1342cff-7c0d-4c5a-8678-f31fb7d71442` |
| Closing sigh and closing emotion (`closing-sigh-en`) | 7.1% | 7.1% | `[/SIGH]` | 0 | `20261226_067e7290-b89d-4833-add9-1440b1c71322` |
| Hinglish · Skip the standup (`mix-hinglish`) | 11.8% | 0.0% | 0 | 0 | `20261226_24ecfbae-a774-4e2d-a2ee-3b99a407eb04` |
| Tanglish · Beach plan (`mix-tanglish`) | 0.0% | 0.0% | 0 | 0 | `20261226_d2c2f131-42b1-4774-97f5-acaa0d6acd59` |
| Benglish · Surprise party (`mix-benglish`) | 0.0% | 0.0% | 0 | 0 | `20261226_95bffb58-8789-4844-a9f3-36ee32d53aa1` |
| English · Payment receipt (`numbers-en`) | 96.2% | 76.9% | 0 | 0 | `20261226_967d29f1-8d14-49ff-85b4-10ad1163a391` |
| Hindi · Payment receipt (`numbers-hi`) | 7.1% | 7.1% | 0 | 0 | `20261226_09b11a5e-68e1-4ac2-a55d-c3033626f4b5` |

## Bug 4 (High): closing sound tags are spoken without a warning

`</whisper>` and `</sad>` are silently ignored. `[/LAUGH]` and `[/SIGH]` are not: a scrap of the tag is spoken in the middle of the script.

| Script | Voice | Saaras heard | Request ID |
| --- | --- | --- | --- |
| `…The baby is asleep. [LAUGH] [/LAUGH] Now we can talk.` | `aparna_en_companion` | "The baby is asleep. **By LA.** Now we can talk." | `20261226_8e36b7cf-bac6-4d4b-a960-c0725faf9a83` |
| `The baby is asleep. [/LAUGH] Now we can talk.` | `aditi_en_stories` | "The baby is asleep. **By La.** Now we can talk." | `20261226_a1342cff-7c0d-4c5a-8678-f31fb7d71442` |
| `…But the new one is bright. [SIGH] [/SIGH] Let us unpack.` | `aparna_en_companion` | "but the new one is bright. **By** Let us unpack." | `20261226_067e7290-b89d-4833-add9-1440b1c71322` |

- **Expected:** ignored like `</whisper>`, or named in `warnings`. **Actual:** 3 of 3 clips leaked, and `warnings` was `[]`.
- **It will happen in agents.** Sarvam's `sarvam-105b-conversations` wrote `[/happy]` in one test call (`20261226_1ab3ad45-6987-46c2-880c-0274d93ab5a8`), and `</excited>` in a voice agent turn although its prompt says never to close a tag (`20261226_feb2f931-65fe-413e-aaa4-318bb3dbf911`). Neither reached the voice in our app.
- **WER hides it.** The third clip scores only 7.1% WER. Our Day 1 detector missed all three, because it took "asleep by la" for a garbled "asleep". That is fixed, and the three transcripts are now tests.

**Workaround.** Remove closing tags before synthesis: `re.sub(r"\[\s*/[^\]]*\]", " ", text)`.

**Suggested fix.** Treat `[/TAG]` like `</tag>`, and report both in `warnings`.

## Bug 5 (Medium): Saaras writes numbers differently by language

The same kind of receipt, spoken correctly in both languages:

| | English | Hindi |
| --- | --- | --- |
| Script | `Your UPI payment of ₹12,450 is confirmed. The next EMI of ₹1,05,000 is due on 26/12/2026 at 6:30 PM IST.` | `आपका ₹12,450 का UPI payment हो गया। अगली EMI ₹1,05,000 की है, जो 26/12/2026 को शाम 6:30 बजे IST तक देनी है।` |
| Saaras | "…payment of **twelve thousand four hundred and fifty rupees**… due on **twenty sixth December twenty twenty six**…" | "…**₹12,450** का UPI payment… **26 December, 2026** को शाम 6:30 IST तक…" |
| WER (adjusted) | **96.2%** (76.9%) | 7.1% (7.1%) |
| Values spoken correctly | **7 of 7** | **7 of 7** |
| Request ID | `20261226_967d29f1-8d14-49ff-85b4-10ad1163a391` | `20261226_09b11a5e-68e1-4ac2-a55d-c3033626f4b5` |

- **Expected:** Sarvam's [model page](https://docs.sarvam.ai/voice-agents/build/models.md) describes native-language output "with number and entity normalization". **Actual:** the English clip came back as words in `transcribe` mode (3 of 3 passes) and in `codemix` mode (2 of 2).
- **It is not consistent within English either.** In a voice agent turn, the date became "15th June 2024" while ₹12,450 stayed "twelve thousand four hundred and fifty rupees" (`20261226_2165d9a6-c42c-4bf4-a70f-07181850f911`).
- **The voice did well.** ₹1,05,000 was read the Indian way, "one lakh five thousand", and UPI, EMI and IST were spelled out.

**Workaround.** Do not score numbers with WER. The probes list the accepted spoken forms of every value and look for them in the `verbatim` transcript (`missed_entities()` in `metrics.py`). We added one Hindi spelling, छः for छह, to that list after the run.

**Suggested fix.** Normalize English amounts like Hindi ones, or document which languages and values are covered.

## Bug 6 (Low): emotion tags do not stack

`<whisper> <excited> We won the final…` asks for an excited whisper. The API resolves `<excited>` to `<happy>`, and then drops the whisper: `conflicting tags '<whisper> <happy>' resolved to '<happy>'`. In the same clip, `<sad> <fear>` became `<fear>`. Both times the last tag won. Request ID: `20261226_4574483c-fa1b-4584-a6c7-9331a112ab93`.

**The warning is good**, and it is what Bugs 1 and 4 lack. **Workaround:** use one emotion tag per sentence. **Suggested fix:** document the last-tag rule, or let `<whisper>` combine with an emotion, since it is a way of speaking rather than a feeling.

## What held up

- **Code-switching.** Hinglish, Tanglish and Benglish in mixed script scored 0% adjusted WER, with suffixes on English words such as `beach-க்கு` and `office-এ`. The only raw error was "standup" against "stand-up". This confirms the workaround for Bug 2.
- **Sound tags in a row.** `[LAUGH] [SIGH]` and `[COUGH] [LAUGH] [SIGH]` were not read out. The pauses hold bursts of sound rather than silence, but a transcript cannot show whether every sound was performed. When the same sound repeats, the API merges it and says so.

## Voice agent latency

Four turns with the app's own pipeline: `sarvam-105b-conversations`, then Bulbul over REST.

| Persona | LLM | TTS | Caller waits | WER | Leaks | TTS request ID |
| --- | --- | --- | --- | --- | --- | --- |
| Support Agent, turn 1 | 0.40 s | 2.72 s | 3.12 s | 42.9% (numbers) | 0 | `20261226_2165d9a6-c42c-4bf4-a70f-07181850f911` |
| Support Agent, turn 2 | 0.33 s | 2.27 s | 2.61 s | 20.6% (numbers) | 0 | `20261226_e5f254db-db0b-4e7d-aa1a-c247266865d7` |
| Hinglish Coach | 0.28 s | 1.33 s | 1.61 s | 5.9% | 0 | `20261226_50f9debe-3910-41b2-8322-1f99e8c1438c` |
| Storyteller | 0.31 s | 1.80 s | 2.11 s | 0.0% | 0 | `20261226_e58c7517-9946-4bb0-852a-caed0f2b95e5` |

Speech synthesis is over 80% of the wait. A real call should stream it, which we have not measured.

## Developer experience

- **Voice Agents: a second kind of key.** The platform answers the model API key with 401 "Invalid API key format", and an agent needs an org ID, a workspace ID and an app ID. The public OpenAPI file has no call that creates an agent. *Suggestion:* accept one key everywhere, or say in the SDK quickstart where the key and the three IDs come from.

- **Sarvam 105B: reasoning uses up `max_tokens`.** Reasoning goes into `reasoning_content` but counts towards `max_tokens`. With a budget of 800, our calls always ended before the answer started, leaving `content` empty. Short scripts used up to 1,800 tokens and run diagnoses up to 7,700. We set 10,000 with `reasoning_effort="low"`, and fall back to a JSON schema request, which skips the reasoning. *Suggestion:* a separate reasoning budget, or a clear warning when reasoning consumed all of it.
- **Mayura: no way to protect inline tags.** A translated script must keep `<happy>` and `[LAUGH]` exactly as written. We swap tags for numbered markers (`⟦0⟧`), restore them afterwards, and translate piece by piece if a marker is lost, repeated or moved. *Suggestion:* a `preserve_tags` option, since tagged scripts are the TTS model's own input format.
- **Saaras: 30 second limit on the REST API.** A 500 character script can produce a longer clip. `backend/app/audio.py` splits WAVs at the quietest point before 28 seconds, then we join the transcripts. *Suggestion:* a chunking helper in the SDK, or an error that points to the batch API.

## How the scoring works

- **WER is not capped.** Extra words can push it past 100%. The API returns adjusted WER next to it, never in place of it.
- **Supported tags** count as leaked if their words, or something that sounds like them, occur more often in the transcript than in the script.
- **Unsupported tags** also count as leaked if the transcript has extra words exactly where the tag stood. That is what catches "H S P". An unrelated ASR insertion in that spot would be counted too. Closing tags are treated as unsupported.
- **Suites are kept apart.** Headline numbers use only the 11 baseline runs. Probe runs and visitor runs are reported separately.
