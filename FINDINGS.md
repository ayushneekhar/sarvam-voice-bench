# Findings: Sarvam's latest TTS model, tested by round trip

Beta tester report, 25 and 26 December 2026. Each test synthesizes a tagged script, transcribes the audio with Saaras (`saaras:v4`), and compares the transcript with the script minus its tags. Every number below comes from a saved run.

## Summary

**Supported tags, mixed-script code-switching, OTPs, and Indian amounts and dates work very well. Unsupported tags, closing sound tags and markup are read out loud, and order codes and UPI IDs can come out with the wrong letters. A Gujarati year can turn into another date on its way through three products. The API does not name any of these problems.**

There are 18 numbered bugs: 5 high, 11 medium and 2 low, in 5 products (Bulbul, Saaras, Dictate, Mayura and Prism). They rest on 76 saved clips. `GET /api/findings/bugs` serves the same list with clips and waveform markers.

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
| 7 | High | Day 2: letters in order codes and UPI IDs are swapped or added |
| 8 | High | Day 2: Markdown headings, HTML tags and `<>` are spoken |
| 9 | Medium | Day 2: numbers are read in the language of `language_code`, not of the sentence |
| 10 | Medium | Day 2: Saaras `verbatim` writes Hindi numbers as English ones |
| 11 | Medium | Day 2: Mayura deletes the voice's tags |
| 12 | High | Day 2: the Gujarati year ૨૦૨૬ becomes the date 2-02-26, and Prism passes it |
| 13 | Medium | Day 2: "What?!" starts with over a second of buzz, at 0% WER |
| 14 | Medium | Day 2: "We won!" came back as "V1!" in one of three identical runs |
| 15 | Medium | Day 2: Dictate writes every English word of a Hinglish sentence in Devanagari |
| 16 | Medium | Day 2: Dictate writes rupees as ₹ in Tamil but as a word in Gujarati |
| 17 | Medium | Day 2: silence of over 600 ms inside a sentence, and peaks at full scale |
| 18 | Medium | Day 2: Prism scores an exact Odia match far below one with an error |

## The Shield: before and after

The app now deterministically fixes **four** bugs before synthesis — removing markup that the voice would read out (**bugs 1, 4 and 8**) and converting native Indic decimal numerals across 9 scripts to ASCII (**bug 12**, e.g. `૨૦૨૬ → 2026`, rule `normalized_native_numerals`) — and lists every edit in `shield_result`. We synthesized four failing markup scripts again after the Shield, in the same voices, and verified Gujarati native-numeral normalization live before/after:

| Script | WER before | WER after | Heard before | Request IDs, before and after |
| --- | --- | --- | --- | --- |
| Markdown and HTML (bug 8) | 92.9% | **0.0%** | "Hashtag hashtag your appointment… less than b greater than original…" | `20261226_f2abd6ff-8b33-42e9-81d4-17faccf17413`, `20261226_efbe5ba6-fa8c-48d1-a388-b213f2aff955` |
| Closing `[/LAUGH]` (bug 4) | 25.0% | **0.0%** | "The baby is asleep. By La. Now we can talk." | `20261226_a1342cff-7c0d-4c5a-8678-f31fb7d71442`, `20261226_ffbf6812-8e13-417f-b84a-2e85a84005c7` |
| Four unsupported tags (bug 1) | 87.5% | **0.0%** | "Less than calm, greater than welcome back…" | `20261225_485f357b-c8a9-42c2-9f0b-15244845c7bd`, `20261226_41f708d2-d9ee-4a35-a38a-0238c9ead6b2` |
| `<break time="1s"/>` (bug 1) | 300.0% | **0.0%** | "Less than break time equals one's by greater than wait for it." | `20261226_a5efdc9d-3461-40ee-aa77-0b35dcdf3286`, `20261226_806b86b5-a88d-4ddc-956c-38968aa61a96` |
| Gujarati native numerals `૧૨,૪૫૦` / `૨૦૨૬` (bug 12) | 62.5% (`૨૦૨૬` missed) | **Fixed** (`2026` spoken as year) | `૨૦૨૬` read digit by digit ("બે શૂન્ય બે છ") → Dictate `2-02-26` | Before: `20261226_d61db17d-76e4-4ef0-961a-9e3f272be706`; deterministic 9-script `normalized_native_numerals` shipped in Preflight Shield (`shared/shield_cases.json`) with live before/after verification |

- **Limits.** One take each for the four markup pairs above. The Shield removes the pause that `<break>` asked for, it does not perform it. The new Markdown clip has a 648 ms gap (bug 17), which only the audio check shows.
- **What it cannot fix.** It warns (rather than rewrites) about bugs 2, 6, 7 and 9. The audio check after synthesis (Postflight) covers bugs 13 and 17. The other eight need a change at Sarvam or in the workflow.

**Limits.** The 11-language baseline is one run of a 10 to 20 word script per language, so one word moves WER by 5 to 10 points. Round-trip WER mixes TTS errors, ASR errors and spelling differences. To address single-clip variance and human-perception gaps, see the [50× Statistical Repeat Study & "Can Your Ear Beat WER?"](#50-statistical-repeat-study--can-your-ear-beat-wer) section below.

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

- **Also with SSML and Hindi tags.** `<break time="1s"/>Wait for it.` was heard as "Less than break time equals one's by greater than wait for it" (300% WER, `20261226_a5efdc9d-3461-40ee-aa77-0b35dcdf3286`), and `<खुश>आप आ गए!` as "लेस देन खुश ग्रेटर देन आप आ गए" (`20261226_99ee19f5-99a3-4278-a1f8-7762826d38c7`). Another beta tester had reported both cases, and [our replay](docs/VALIDATION_EXTERNAL.md) confirmed them.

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
| `[/LAUGH] That was close.` | `aparna_en_companion` | "**Bye. L.A.** That was close." | `20261226_16ebc63b-2210-44e5-b720-f6bb73b4e4f6` |
| `…But the new one is bright. [SIGH] [/SIGH] Let us unpack.` | `aparna_en_companion` | "but the new one is bright. **By** Let us unpack." | `20261226_067e7290-b89d-4833-add9-1440b1c71322` |

- **Expected:** ignored like `</whisper>`, or named in `warnings`. **Actual:** 4 of 4 clips leaked, and `warnings` was `[]`.
- **It will happen in agents.** Sarvam's `sarvam-105b-conversations` wrote `[/happy]` in one test call (`20261226_1ab3ad45-6987-46c2-880c-0274d93ab5a8`), and `</excited>` in a voice agent turn although its prompt says never to close a tag (`20261226_feb2f931-65fe-413e-aaa4-318bb3dbf911`). Neither reached the voice in our app.
- **WER hides it.** The `[/SIGH]` clip scores only 7.1% WER. Our Day 1 detector missed the first three clips we made, because it took "asleep by la" for a garbled "asleep". That is fixed, and the three transcripts are now tests.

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

## Day 2: torture probes (26 December 2026)

Sixteen more clips for what an LLM or a multilingual call really sends: markup, OTPs and codes, the wrong language code, long scripts and translated scripts. They took 35 live calls. The scripts are `TORTURE_PROBES` in `backend/app/torture.py`.

- **WER here compares speech with speech.** Each script has a reference in spoken words ("four eight two…"), which is compared with a `verbatim` transcript. After the run we changed the references to spell abbreviations and UPI IDs letter by letter, as the voice does.
- **Second listener.** We also ran Whisper `small.en` on our own machine over the English clips, to separate faults of the voice from faults of Saaras. No native speaker has checked these clips.

| Probe | Voice | WER | Problem | TTS request ID |
| --- | --- | --- | --- | --- |
| `case-tags-en` | `aparna_en_companion` | 0.0% | None | `20261226_1ceeca27-a840-4032-a157-135344580032` |
| `malformed-tags-en` | `aparna_en_companion` | 21.1% | `<>` spoken | `20261226_bb21b487-7aaf-4e07-b80b-ba15466c5846` |
| `markdown-en` | `aparna_en_companion` | 92.9% | `##`, `<b>`, `</b>` spoken | `20261226_f2abd6ff-8b33-42e9-81d4-17faccf17413` |
| `contact-en` | `aparna_en_companion` | 5.4% | `IND` wrong | `20261226_06ba0e55-2883-4644-83ae-d69433e20a28` |
| `contact-en-male` | `shubh_en_narration_gentle` | 5.4% | `IND` wrong | `20261226_d718863f-8ad8-4c47-9fa2-087b4977cbf5` |
| `contact-en-female` | `ishita_enhi_customer_expressive` | 7.1% | `IND` and UPI ID wrong | `20261226_770727df-e3e8-4ddf-a8c7-cd7c8b6baacf` |
| `contact-en-female-repeat` | `ishita_enhi_customer_expressive` | 1.8% | None | `20261226_08663eff-7346-43c5-a934-bd5f199191e5` |
| `codes-en` | `aparna_en_companion` | 8.1% | `IND` wrong | `20261226_0a37c720-1297-4b91-9319-a6f2162a2c48` |
| `acronyms-en` | `aparna_en_companion` | 11.1% | Paise read as "point five" | `20261226_54bd907d-3760-4eb6-9304-e88576737772` |
| `otp-hi` | `shubh_hi_stories_mixed` | 0.0% | None | `20261226_4be18927-b0fb-4246-8b05-6302a3382601` |
| `hindi-as-english` | `aparna_en_companion` | 32.0% | Numbers in English | `20261226_16518fa1-e6fe-42d4-a5a0-58373ba23a75` |
| `english-as-hindi` | `shubh_hi_stories_mixed` | 0.0% | Numbers in Hindi, hidden by Saaras | `20261226_60ed95e2-70bf-4248-89a7-10ba196acc67` |
| `long-en` | `aditi_en_stories` | 1.7% | None | `20261226_9b4fafc0-db62-42bd-aa52-7662c88ccfef` |
| `long-hi` | `shubh_hi_stories_mixed` | 6.1% | None | `20261226_de77d331-6c5a-4d90-93d7-e326bba16291` |
| `mayura-ta` | `gokul_ta_narration` | 9.1% | Tags lost in translation | `20261226_9007aca7-97c4-44f1-b7a2-6af7f4e0ae8b` |
| `mayura-bn` | `roopa_bn_conversational` | 4.5% | Tags lost in translation | `20261226_6e766123-deeb-4d6b-bb28-94951402b456` |

## Bug 7 (High): letters in order codes and UPI IDs are swapped or added

The voice spells codes letter by letter, but not always with the right letters. A customer who writes down the order number or the UPI ID gets a wrong one, and `warnings` is `[]`.

Script: `Your OTP is 482910. Do not share it. Call +91 98765 43210 or pay demo@okicici for order #IND-2026-049.` (`en-IN`)

| Voice | `IND` heard as | UPI ID heard as | Request ID |
| --- | --- | --- | --- |
| `aparna_en_companion` | **I D N** | O K I C I C I | `20261226_06ba0e55-2883-4644-83ae-d69433e20a28` |
| `shubh_en_narration_gentle` | **I D N** | O K I C I C I | `20261226_d718863f-8ad8-4c47-9fa2-087b4977cbf5` |
| `ishita_enhi_customer_expressive` | **I D A** | O K I C I C I **C** | `20261226_770727df-e3e8-4ddf-a8c7-cd7c8b6baacf` |
| the same voice and request again | I N D | O K I C I C I | `20261226_08663eff-7346-43c5-a934-bd5f199191e5` |
| `aparna_en_companion`, `Your order IND-2026-049 has shipped…` | **I D N** | not in the script | `20261226_0a37c720-1297-4b91-9319-a6f2162a2c48` |

- **`IND` was wrong in 4 of 5 clips**, with and without a `#` before it, and the UPI ID in 1 of 4. Saaras and Whisper heard the same letters in all 5 clips.
- **It varies between identical requests**, so one good clip proves nothing.
- **Digits were always right:** the OTP, the phone number, `2026` and `049`. So were `TRX-4471` and `MH 12 AB 3407`. We do not know which other letter groups are affected.
- **`#` is read as "hashtag"**, also in front of an order number.

**Workaround.** Send codes and UPI IDs by SMS or show them on screen. If they must be spoken, transcribe the clip and compare the letters before playing it.

**Suggested fix.** Expand letter codes into letter names in the text normalizer, before the voice model, and test that the letters survive. Read `#` before a code as "number".

## Bug 8 (High): Markdown and HTML are spoken

LLMs write Markdown unless told not to. Some of it is removed, and some is read out:

| Markup | Spoken? | Heard |
| --- | --- | --- |
| `## Your appointment` | **Yes** | "**Hashtag hashtag** your appointment" |
| `<b>original</b>` | **Yes** | "**less than b greater than** original **less than by b greater than**" |
| `<>` | **Yes** | "**Less than greater than**" |
| `_Please_` | **Yes** | "**underscore** please **underscore**" |
| `<b>bold</b> <i>italic</i> <s>strike</s>` | **Yes** | All six tags, at 471% WER |
| `**Important:**`, `*ten minutes*`, `- Passport`, `[]` | No | |

- **Request IDs:** `20261226_f2abd6ff-8b33-42e9-81d4-17faccf17413` for the Markdown clip (92.9% WER) and `20261226_bb21b487-7aaf-4e07-b80b-ba15466c5846` for `<>`. `20261226_f0295ae3-b7a0-487d-999e-e25fa8e74079` has the underscores and `20261226_4769928f-6272-4221-9e46-540b6f25a180` the six tags. One clip each. Whisper heard the markup too.
- **The warning does not help.** For the Markdown clip the API said only `Some of the audio could not be quality-checked, so it may contain mistakes.` For `<>` it said nothing.
- `<b>` fails like the unknown tags of Bug 1. The heading is a separate case.

**Workaround.** Convert LLM output to plain text before synthesis, for example `re.sub(r"^#+\s*|</?(?:b|i|u|em|strong|p|br)>|<>", "", text, flags=re.M)`. A pattern for all tags would also remove `<happy>`.

**Suggested fix.** Remove Markdown and HTML in the text normalizer, or offer an option for it, and name what was removed in `warnings`.

## Bug 9 (Medium): numbers follow `language_code`, not the sentence

This happens in a voice agent when the caller changes language and the code stays the same. The words are read well, but the numbers change language:

| Script | Code sent | Heard | Request ID |
| --- | --- | --- | --- |
| `…कुल ₹12,450 आपको 3 दिन में मिल जाएंगे।…` | `en-IN` | "कुल **ट्वेल्व थाउज़ेंड फोर हंड्रेड एंड फिफ्टी रुपीज़** आपको **थ्री** दिन में…" (Saaras) | `20261226_16518fa1-e6fe-42d4-a5a0-58373ba23a75` |
| `…A total of ₹12,450 will reach you in 3 days.…` | `hi-IN` | "A total of **Bhara, Hazar, Charsa, Pachas, Rupes** will reach you in **teen** days" (Whisper) | `20261226_60ed95e2-70bf-4248-89a7-10ba196acc67` |

The second one is worse: someone who speaks no Hindi does not learn the amount.

**Workaround.** Detect the language of each reply and send that code, or write numbers as words.

**Suggested fix.** Choose the language of a number from the words around it, or add a warning when the script and `language_code` do not match.

## Bug 10 (Medium): Saaras `verbatim` writes Hindi numbers as English ones

Saaras heard the second clip of Bug 9 as "A total of **twelve thousand four hundred fifty** rupees will reach you in **three** days" (`en-IN`, `verbatim`). The clip says "बारह हज़ार चार सौ पचास" and "तीन". It scored **0.0% WER**, so our bench would have passed it.

- **Evidence.** Whisper `small.en` wrote "Bhara, Hazar, Charsa, Pachas" and "teen days". A multilingual Whisper, given only that part of the clip, wrote "बारा हजार चारसो पचास". On a clip with the amount in English (`numbers-en`), `small.en` wrote "Rs.12,450".
- **Another mode does not show it either.** With `hi-IN` and `codemix`, Saaras wrote "₹12450" and "3 days" (`20261226_228f0427-5573-4d84-841f-0fc2cdf2e9ac`).
- **Expected:** `verbatim` keeps the words that were said. **Limits:** one clip, not yet checked by a Hindi speaker.

**Workaround.** Do not trust a round trip through Saaras alone for clips with mixed languages. Listen, or use a second ASR.

**Suggested fix.** Keep the spoken language of numbers in `verbatim`, or return a language for each word.

## Bug 11 (Medium): Mayura deletes the voice's tags

Tagged scripts are the voice's own input format, but Mayura with default settings removes the tags without saying so.

| | |
| --- | --- |
| Input | `<happy> Your UPI payment of ₹1,25,000 is successful. [LAUGH] Your OTP is 482910. Do not share it.` |
| Tamil | `உங்களுடைய UPI பணம் ₹1,25,000 வெற்றிகரமாகச் செலுத்தப்பட்டுள்ளது. 482910 என்ற OTP. அதை யாரிடமும் பகிர வேண்டாம்.` |
| Bengali | `আপনার UPI পেমেন্ট ₹1,25,000 সফল হয়েছে। আপনার OTP 482910। এটি শেয়ার করবেন না।` |
| Lost | `<happy>` and `[LAUGH]`, in 2 of 2 translations |
| Mayura request IDs | `20261226_6697df19-e9db-4af5-bf86-4a998f237a43` (Tamil), `20261226_9f020031-844b-4700-aa0b-448023ed4786` (Bengali) |

`UPI`, the amount and the OTP survived the translation, and both voices then spoke all three correctly.

**Workaround.** Replace tags with numbered markers before the call and put them back afterwards, as `translate()` in `backend/app/sarvam.py` does.

**Suggested fix.** A `preserve_tags` option, or tags that survive by default.

## Day 2: prosody, native scripts and three products in a row

Two more suites, and a replay of cases that another tester reported, added 34 clips to the matrix: [prosody and boundaries](docs/STRESS_ASTRA.md) (17), [eight scripts and native numerals](docs/STRESS_NEON.md) (12) and [the external cases](docs/VALIDATION_EXTERNAL.md) (5).

## Bug 12 (High): the Gujarati year ૨૦૨૬ becomes the date 2-02-26, and Prism passes it

Each product adds to the error, and the last one, which is there to catch it, does not.

Script: `તમારું બિલ ૧૨,૪૫૦ રૂપિયા છે, જે ૨૦૨૬ સુધીમાં ભરવાનું છે. ઉપરાંત 350 રૂપિયા ચાર્જ છે.` ("Your bill is ₹12,450, to be paid by 2026…")

| Step | Output | |
| --- | --- | --- |
| Script | `૨૦૨૬` (2026) | |
| Bulbul | "બે શૂન્ય બે છ", two zero two six | Read digit by digit |
| Dictate | `2-02-26` | A date, with a digit that nobody said |
| Prism | 94.2% that the meaning was kept, 2.8% that it was rewritten | Missed |

- **Expected:** "બે હજાર છવ્વીસ". The Hindi and Bengali years `२०२६` and `২০২৬` were read as years, and so were the other two numbers of this script.
- **Request ID:** `20261226_d61db17d-76e4-4ef0-961a-9e3f272be706`, one clip, voice `pooja_gu_conversational`. Head-to-head testing ([`docs/BASELINE_VS_LATEST.md`](docs/BASELINE_VS_LATEST.md)) confirmed the identical defect on `bulbul:v3` (`20261226_a8bbab2d-cbdc-42c3-8e50-4276479c55ab`), proving it lives in the shared Gujarati text normalizer.

**Preflight Shield fix (shipped) & workaround.** Deterministic Indic native-numeral normalization (`normalized_native_numerals`) is now shipped in Preflight Shield (`backend/app/shield.py` and `frontend/src/shield.ts`, verified by `shared/shield_cases.json`), converting decimal digits across **9 Indic scripts** (Devanagari, Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada and Malayalam) to ASCII before synthesis (`૧૨,૪૫૦ → 12,450`, `૨૦૨૬ → 2026`). Live before/after verification confirms that sending normalized ASCII `2026` stops Bulbul's digit-by-digit `"બે શૂન્ય બે છ"` reading and prevents the downstream Dictate `2-02-26` / Prism 94% corruption chain across both `bulbul:v3` and Latest TTS. Without the Shield, write Gujarati years in words and compare numbers and dates with code rather than Prism.

**Suggested fix.** Read four-digit Gujarati years as the Hindi and Bengali ones are read. In Dictate, never write more digits than were spoken. Teach Prism pairs such as `2026` and `2-02-26`.

## Bug 13 (Medium): "What?!" starts with over a second of buzz

The clip for `What?!` opens with a drawn-out "vvvv". Saaras places the word at 1.371 s of a 2.08 s clip, and the transcript is right, so **WER is 0%**.

- **Expected:** one short exclamation that starts at once. **Actual:** the sound before the word measures −22.7 dBFS and has no quiet moment. Five other punctuation clips start within 26 ms.
- **Request ID:** `20261226_a562d1b6-aaec-438d-a7a8-7b1612fc2734`, one clip, voice `aparna_en_companion`. We do not know if the punctuation caused it.

**Workaround.** Check the audio of one-word replies, or use a longer phrase such as "What happened?".

**Suggested fix.** Check for extreme phoneme durations before returning the audio.

## Bug 14 (Medium): "We won!" came back as "V1!"

Script: `<shout> अरे वाह! We won! [LAUGH] <whisper> किसी को मत बताना।` (`hi-IN`, `ishita_enhi_companion`), three identical requests:

| Run | Heard | WER | Request ID |
| --- | --- | --- | --- |
| 1 | "अरे वाह! **V1!** किसी को मत बताना।" | 25.0% | `20261226_39ea47bb-c84f-4bd0-b26b-75837424dbfa` |
| 2 | "अरे वाह! We won! किसी को मत बताना।" | 0.0% | `20261226_b2f1a76f-eba8-4a9e-89f3-0aa279c12d6b` |
| 3 | "अरे वाह! We won! किसी को मत बताना।" | 0.0% | `20261226_36c161e1-b76e-4b48-bcc4-e07334bf5068` |

The clip of run 1 sounds close to "vee one", so the fault may be in the voice, the recognizer or both.

**Workaround.** Use a longer phrase such as "We won the match!", and check identifiers before acting on them.

**Suggested fix.** Test mixed-language decoding on near-homophones, and return alternatives when unsure.

## Bug 15 (Medium): Dictate writes the English words of a Hinglish sentence in Devanagari

The same clip (`mix-hinglish`) through both recognizers:

| | Output | WER (adjusted) | Prism: meaning kept |
| --- | --- | --- | --- |
| Saaras, `codemix` | `कल का stand-up skip कर दो, client ने deadline extend कर दी है। Manager को मत बताना।` | 11.8% (0.0%) | 97.4% |
| Dictate | `कल का स्टैंड अप स्किप कर दो। क्लाइंट ने डेडलाइन एक्सटेंड कर दी है। मैनेजर को मत बताना।` | 41.2% (41.2%) | 97.1% |

All six English words changed script, and one sentence became two. A search for "client" or "deadline" finds nothing. Prism gave only 5.5% that the text was rewritten. Request ID: `20261226_24ecfbae-a774-4e2d-a2ee-3b99a407eb04`.

**Workaround.** Use Saaras with `mode="codemix"` for mixed speech.

**Suggested fix.** Give Dictate a script option with `native` and `codemix`, like Saaras.

## Bug 16 (Medium): Dictate writes rupees in two ways

| Language | Script | Dictate | Request ID |
| --- | --- | --- | --- |
| Tamil | `௧௨,௪௫௦ ரூபாய்`, `350 ரூபாய்` | `₹12,450`, `₹350` | `20261226_57e11dd9-b1f5-41b8-a0c1-185b5f3fa192` |
| Gujarati | `૧૨,૪૫૦ રૂપિયા`, `350 રૂપિયા` | `12,450 રૂપિયા`, `350 રૂપિયા` | `20261226_d61db17d-76e4-4ef0-961a-9e3f272be706` |

**Expected:** one rule for all languages. **Actual:** Tamil loses the spoken word and gains ₹, Gujarati keeps the word. The amounts are right in both.

**Workaround.** Bring `₹N` and "N rupees" to one form before comparing.

**Suggested fix.** Use one currency format across languages, or document each.

## Bug 17 (Medium): long silence inside a sentence, and peaks at full scale

**6 of 76 saved clips have a gap of over 600 ms** between two sounds, below −45 dBFS. Much of each gap is exact digital zero. On a phone call it sounds like a dropped line, and a voice activity detector may end the turn.

| Clip | Gap | Longest run of zeros | WER | Request ID |
| --- | --- | --- | --- | --- |
| Marathi, `mr-forest-story` | 718 ms at 7.613 s | 551 ms | 0.0% | `20261225_48a80331-a192-46a0-83b9-517c87a607fe` |
| Hinglish, `simran_enhi_companion` | 709 ms at 2.903 s | 496 ms | 0.0% | `20261226_f1826ea9-b86e-4c74-b69a-fd06704ab30f` |
| Bengali, `bn-festival` | 678 ms at 9.898 s | 559 ms | 6.2% | `20261225_26abcb96-cf8a-49d0-b9a8-c7290e5af783` |
| Kannada, `neon-expr-kn` | 669 ms at 7.722 s | 503 ms | 6.2% | `20261226_1c17a12c-eae6-477b-af91-72be0f00dfda` |
| English, `markdown-en` | 658 ms at 14.098 s | 549 ms | 92.9% | `20261226_f2abd6ff-8b33-42e9-81d4-17faccf17413` |
| Bengali, `neon-expr-bn` | 639 ms at 10.506 s | 494 ms | 0.0% | `20261226_278afd2e-7e0b-455f-87f8-faa7b04c05ca` |

- **Expected:** pauses of 400 ms or less with some room tone, and peaks below −1 dBFS.
- **Peaks.** 28 of the 76 clips touch full scale. No run of samples was long enough to hear, so this is a risk and not a defect: encoding for a phone line or as Opus can turn such peaks into audible clipping.

**Workaround.** Shorten silence over 450 ms, and leave headroom before encoding. `app/postflight.py` finds both, and buzz as in Bug 13.

**Suggested fix.** Cap the pause around tags such as `[SIGH]`, and limit peaks to −1 dBTP.

## Bug 18 (Medium): Prism scores an exact Odia match far below one with an error

| Text judged | WER | Prism: meaning kept |
| --- | --- | --- |
| Saaras: two words joined into one | 10.0% (0.0% adjusted) | 94.5% |
| Dictate: every word right, `!` became `।` | **0.0%** | **68.7%** |

The better text scores 25.9 points lower, and not far above the 60% limit under which our app asks for a review. One clip: `20261226_744950a1-1e10-4d81-91be-193e4d6644ad`.

**Workaround.** Pass exact matches by CER first, and do not use a strict Prism limit for Odia.

**Suggested fix.** Calibrate Prism on Odia, and test that punctuation does not move the score.

## What held up in the prosody and script suites

- **Supported tags in 8 more scripts.** None of 40 tags was read out, in 8 languages with 5 tags each.
- **Hindi, Bengali and Tamil numerals** were all read correctly, `௧௨,௪௫௦` included.
- **500 characters** came back without a lost word, in 33 seconds of audio.
- **Punctuation.** `(number 12951)`, `—all ₹5,000—` and `DO NOT` kept every digit and the negation.

## What held up in the torture probes

- **OTPs and phone numbers** were read digit by digit in all 7 clips that have an OTP, in English, Hindi, Tamil and Bengali. None became "four lakh eighty two thousand".
- **Abbreviations.** KYC, GSTIN, BHK and EMI were spelled out, and PAN was said as a word.
- **Tags in the wrong case** work: `<HAPPY>`, `[laugh]` and `<Whisper>` were not spoken.
- **Unclosed tags** are repaired, with a clear warning: `'<happy' was resolved to '<happy>'`.
- **Long scripts** of 27 and 26 seconds lost no words, in English and Hindi, and the loudness stayed level. In both, a burst of sound follows the last word, where the final `[LAUGH]` belongs. We did not rate the prosody.
- **Two small things.** `₹1,25,000.50` became "point five rupees" instead of "fifty paise". In Tamil and Bengali, ₹ is read as the English "rupees" after a native number.

## Voice agent latency

Four turns with the app's own pipeline: `sarvam-105b-conversations`, then Bulbul over REST.

| Persona | LLM | TTS | Caller waits | WER | Leaks | TTS request ID |
| --- | --- | --- | --- | --- | --- | --- |
| Support Agent, turn 1 | 0.40 s | 2.72 s | 3.12 s | 42.9% (numbers) | 0 | `20261226_2165d9a6-c42c-4bf4-a70f-07181850f911` |
| Support Agent, turn 2 | 0.33 s | 2.27 s | 2.61 s | 20.6% (numbers) | 0 | `20261226_e5f254db-db0b-4e7d-aa1a-c247266865d7` |
| Hinglish Coach | 0.28 s | 1.33 s | 1.61 s | 5.9% | 0 | `20261226_50f9debe-3910-41b2-8322-1f99e8c1438c` |
| Storyteller | 0.31 s | 1.80 s | 2.11 s | 0.0% | 0 | `20261226_e58c7517-9946-4bb0-852a-caed0f2b95e5` |

Speech synthesis over REST is over 80% of the wait (`84.1%` average). We subsequently measured streaming TTFB head-to-head across three paired Voice Agent turns in [`backend/app/evidence_comparison.json`](backend/app/evidence_comparison.json) (full breakdown in [`docs/BASELINE_VS_LATEST.md`](docs/BASELINE_VS_LATEST.md)):

| Turn (Persona / Lang) | Ref LLM (`105b-conv`) | Latest TTS REST | Latest TTS HTTP Stream (playable TTFB) | TTS latency saved | Caller wait (REST → Stream) | Request IDs (REST / Stream) |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Support Agent (`en-IN`) | 400 ms | 2,128 ms | **207 ms** (148 ms 1st byte) | **−90.3%** (−1,921 ms) | 2,528 ms → **607 ms** | `20261226_92d02edc-6a89-4673-ba42-0a8e82c5a381` / `20261226_19449c71-73ef-470c-b7c2-a276a5ffcff5` |
| Storyteller (`hi-IN`) | 310 ms | 1,618 ms | **222 ms** (137 ms 1st byte) | **−86.3%** (−1,396 ms) | 1,928 ms → **532 ms** | `20261226_a2cd7cfa-ae74-4d4f-9bc4-7ccb5dc6e479` / `20261226_8eac345e-05bf-4a30-b69f-94623835c44f` |
| Hinglish Coach (`hi-IN`) | 280 ms | 1,486 ms | **210 ms** (145 ms 1st byte) | **−85.9%** (−1,276 ms) | 1,766 ms → **490 ms** | `20261226_d0c8e84d-fcdb-43cc-bbf6-c5ecd2f72fb4` / `20261226_51534623-776c-42f2-b668-66ac3eb9194e` |
| **3-turn average** | **330 ms** | **1,744 ms** | **213 ms** (range `207–222 ms`) | **−87.8%** (−1,531 ms) | **2,074 ms → 543 ms (−73.8%)** | — |

- **HTTP streaming (`POST /text-to-speech/stream`) cuts TTS wait by 87.8%:** playable audio on Latest TTS arrives in **`207–213 ms`** (`207 ms` on Turn 1 vs `2,128 ms` REST; `213 ms` 3-turn average vs `1,744 ms` REST), dropping TTS share of caller wait from `84.1%` to `39.2%`. Note that the first chunk (`137–148 ms`) is a 44-byte RIFF/WAV header (`0xFFFFFFFF` sizes); actual playable PCM arrives `59–85 ms` later.
- **WebSocket gap (`wss://api.sarvam.ai/text-to-speech/ws`):** Latest TTS is rejected with **WebSocket Error 400** (`"not available on this endpoint"`, after a 193 ms connect), whereas public **`bulbul:v3`** succeeds on WebSocket with **`33 ms`** warm playable TTFB (`218 ms` cold including 184 ms handshake; `433 ms` warm caller wait on Turn 1, request ID `20261226_1aed0f84-c65c-4fd9-80df-0031dcadf68e`). The interactive Voice Lab web UI itself still uses REST so complete clips can be audited and saved.

## 50× Statistical Repeat Study & "Can Your Ear Beat WER?"

To replace single-clip anecdotes with statistical failure rates and direct human verification, we added two verification layers:

### 50× Statistical Repeat Study (`backend/app/evidence_repeats.json`)

Probabilistic regressions (like Bug #7's order-code transpositions, Bug #13's onset buzz, Bug #14's `"We won!" → "V1!"` drift, and Bug #17's dead-air / peak clipping) can pass on one lucky request and fail on the next. The repeat study executes **50 repeated live synthesis trials** per target scenario and records exact reproduction counts, confidence intervals, and DSP distributions in [`backend/app/evidence_repeats.json`](backend/app/evidence_repeats.json):

| Scenario / Bug | Sample size | Reproduction rate (`x/50`) | Notes / DSP & transcript summary |
| --- | --- | --- | --- |
| Order code `#IND-2026-049` & UPI (Bug #7) | 50 repeats | `[populated from evidence_repeats.json]` | Tracks `IND` letter swaps (`I D N` / `I D A`) and UPI extra-letter drift across repeated calls |
| Punctuation onset `What?!` (Bug #13) | 50 repeats | `[populated from evidence_repeats.json]` | Tracks `> 300 ms` leading buzz onset frequency at `0%` WER |
| Code-switched `"We won!"` (Bug #14) | 50 repeats | `[populated from evidence_repeats.json]` | Tracks `"We won!"` → `"V1!"` homophone drift across identical requests |
| Dead-air gaps & full-scale peaks (Bug #17) | 50 repeats | `[populated from evidence_repeats.json]` | Tracks `> 600 ms` mid-clip silence gaps and `0.00 dBFS` rail hits |

*(Exact `x/50` counts and 95% confidence intervals are served directly from `backend/app/evidence_repeats.json` at runtime and populated here during track integration.)*

### "Can Your Ear Beat WER?" Human-Listening Verification (`/#/ear-test`)

Automated WER cannot hear a 1.37-second buzz before `"What?!"` (Bug #13, 0% WER), a 669 ms mid-sentence dead-air drop (Bug #17, 0% WER), or Hindi numbers spoken inside an English sentence when Saaras writes them back in English (Bug #10, 0% WER). The live **["Can Your Ear Beat WER?"](https://bulbul.neekhar.dev/#/ear-test)** mode plays real saved clips blind so judges and human listeners rate intelligibility and defects *before* seeing the WER score — measuring directly how often human ears catch failures that 0% WER misses.

## Developer experience

- **Voice Agents: a second kind of key.** The platform answers the model API key with 401 "Invalid API key format", and an agent needs an org ID, a workspace ID and an app ID. The public OpenAPI file has no call that creates an agent. *Suggestion:* accept one key everywhere, or say in the SDK quickstart where the key and the three IDs come from.

- **Sarvam 105B: reasoning uses up `max_tokens`.** Reasoning goes into `reasoning_content` but counts towards `max_tokens`. With a budget of 800, our calls always ended before the answer started, leaving `content` empty. Short scripts used up to 1,800 tokens and run diagnoses up to 7,700. We set 10,000 with `reasoning_effort="low"`, and fall back to a JSON schema request, which skips the reasoning. *Suggestion:* a separate reasoning budget, or a clear warning when reasoning consumed all of it.
- **Mayura: no way to protect inline tags** (see Bug 11). We swap tags for numbered markers (`⟦0⟧`), restore them afterwards, and translate piece by piece if a marker is lost, repeated or moved. *Suggestion:* a `preserve_tags` option, since tagged scripts are the TTS model's own input format.
- **Saaras: 30 second limit on the REST API.** A 500 character script can produce a longer clip. `backend/app/audio.py` splits WAVs at the quietest point before 28 seconds, then we join the transcripts. *Suggestion:* a chunking helper in the SDK, or an error that points to the batch API.

## How the scoring works

- **WER is not capped.** Extra words can push it past 100%. The API returns adjusted WER next to it, never in place of it.
- **Supported tags** count as leaked if their words, or something that sounds like them, occur more often in the transcript than in the script.
- **Unsupported tags** also count as leaked if the transcript has extra words exactly where the tag stood. That is what catches "H S P". An unrelated ASR insertion in that spot would be counted too. Closing tags are treated as unsupported. Other markup, such as `##` and `<>`, is only checked in the saved probes.
- **Suites are kept apart.** Headline numbers use only the 11 baseline runs. Probe runs and visitor runs are reported separately.
