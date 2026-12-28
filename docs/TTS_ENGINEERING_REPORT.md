# TTS engineering report: what to fix first

For Sarvam's TTS team. 28 December 2026. "Latest TTS" is the beta voice model. 18 bugs in 5 products are documented in [FINDINGS.md](../FINDINGS.md) with request IDs. This page adds how often the four headline bugs come back.

**In short:** tag leaks and Gujarati years fail every time, so they are deterministic and can be fixed in the text normalizer. The order code fails in two of three clips. The "What?!" buzz is real but rare. Our own workaround for the Gujarati year did not work, and writing the year in words did.

## Repeat rates

Fresh synthesis every time, one script and one voice per bug. Brackets are 95% Wilson intervals.

| Bug | Latest TTS | `bulbul:v3` | `bulbul:v4-flash` | p50 / p95 latency, Latest TTS |
| --- | --- | --- | --- | --- |
| 1. `<calm>` is read aloud | **50/50** [92.9–100%] | 10/10 [72.2–100%] | 10/10 [72.2–100%] | 2,153 / 2,625 ms |
| 7. `IND` in an order code is misspelled | **34/50** [54.2–79.2%] | 1/10 [1.8–40.4%] | 1/10 [1.8–40.4%] | 2,324 / 2,756 ms |
| 12. Gujarati `૨૦૨૬` is read digit by digit | **50/50** [92.9–100%] | 10/10 [72.2–100%] | 10/10 [72.2–100%] | 1,646 / 1,846 ms |
| 13. "What?!" starts with 0.6 s or more of buzz | **1/50** [0.4–10.5%] | 0/10 [0–27.8%] | 0/10 [0–27.8%] | 491 / 751 ms |

- **Bug 7 looks like a regression.** 33 of the 34 failures are the same swap, "I D N". `bulbul:v4-flash` got 9 of 10 right with the same voice name.
- **Bug 13 is a tail event.** The one repeat had 0.76 s of buzz at 0% WER. The clip we first reported had 1.37 s, and none of the 50 was that long.
- **`warnings` was empty in all 50 clips of each bug.**

## Bug 12: converting the digits is not a fix

| Script sent to Latest TTS | Year read wrong |
| --- | --- |
| `૨૦૨૬`, as typed | **50/50** [92.9–100%] |
| `2026`, after our Preflight Shield | **20/20** [83.9–100%] |
| `બે હજાર છવ્વીસ`, the year in words | **0/20** [0–16.1%] |

The voice says "બે શૂન્ય બે છ" (two zero two six) for either kind of digits, so the fault is in how Gujarati years are expanded and not in the native digits. `૧૨,૪૫૦` in the same script is read correctly. The Shield now warns about every Gujarati year and says to write it in words.

## Streaming

| Support reply, 131 characters, one run | Time to first playable audio |
| --- | --- |
| `POST /text-to-speech` | 2,128 ms |
| `POST /text-to-speech/stream` | **207 ms** |

Over three voice agent turns the averages are 1,744 ms and 213 ms. The WebSocket endpoint answers **400** for Latest TTS ("not available on this endpoint") but accepts `bulbul:v3`, so a realtime client cannot upgrade by changing the model name. Details are in [BASELINE_VS_LATEST.md](BASELINE_VS_LATEST.md).

## Fixes, in order

| | Fix | Bugs | Why now |
| --- | --- | --- | --- |
| **P0** | Drop text in the form of a tag, Markdown or HTML before the voice, and name it in `warnings` | 1, 4, 8 | Every time, and LLMs write it unasked |
| **P0** | Expand letter codes into letter names in the normalizer | 7 | The caller writes down a wrong order number |
| **P0** | Expand Gujarati years as Hindi and Bengali ones are | 12 | Every time, and Dictate then writes a date |
| **P1** | Support Latest TTS on the WebSocket, or document the 400 | – | Blocks realtime clients |
| **P1** | Choose the language of a number from the words around it | 9 | Amounts in a language the caller may not speak |
| **P1** | Check onset, long silence and peaks before returning audio | 13, 17 | WER cannot see these |
| **P2** | Test mixed-language decoding on near-homophones; document that the last emotion tag wins | 14, 6 | |

**Other products.** Saaras: script and number formats that differ by language (2, 3, 5), and Hindi numbers written as English in `verbatim` (10). Mayura: deletes voice tags (11). Dictate: English words in Devanagari (15) and two currency formats (16). Prism: passes the wrong date of bug 12, and scores an exact Odia match too low (18).

## Limits

- A rate holds for one script and one voice. `bulbul:v3` has other voices, so that comparison includes the voice.
- Bugs 1, 7 and 12 are judged from a Saaras transcript. Saaras heard the year correctly in 20 of 20 clips with words, so it is not the cause of bug 12. No native speaker rated the clips.
- Latency was measured from one client with up to 5 requests in flight.

**Run it again** from `backend/`: `scripts/run_repeat_study.py --live` for this table, or `scripts/voice_gate.py --live --model MODEL` as a release gate that exits with 1 on a regression. Data: [`evidence_repeats.json`](../backend/app/evidence_repeats.json).
