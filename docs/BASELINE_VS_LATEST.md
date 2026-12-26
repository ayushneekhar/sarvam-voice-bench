# Public Baseline (`bulbul:v3`) vs. Latest TTS & Streaming TTFB Benchmark

**Date:** 26 December 2026  
**Branch:** `feat/p1-neon-baseline-and-streaming`  
**Harness:** [`backend/scripts/bench_baseline_vs_latest.py`](../backend/scripts/bench_baseline_vs_latest.py)  
**Structured Evidence (UI-ready):** [`backend/app/evidence_comparison.json`](../backend/app/evidence_comparison.json)  
**Saved Audio Clips (gitignored):** `backend/data/clips/` (25 WAVs covering all 9 head-to-head pairs + 7 streaming/REST Voice Agent turns)  
**Live API Call Spend:** **25 / 25 billed calls** (27 total attempts including 2 zero-cost 400 capability rejections; 8 verified same-day/prior-day clips of Sarvam's latest TTS model reused for zero duplicate spend).

---

## Executive Summary

**Sarvam's latest TTS model delivers a generational leap over `bulbul:v3` on expressive tags, mixed-script code-switching, dead-air stability, and REST speed — cutting average adjusted WER from `61.3%` to `28.4%` (`-32.9 pp`), eliminating `100%` of supported-tag leaks, removing mid-clip dead-air gaps (`2 -> 0` clips), and running `22.4%` faster on REST (`2,312 ms -> 1,794 ms`).**

**However, our head-to-head scorecard also isolates three concrete engineering gaps for Team Sarvam:**
1. **Two confirmed regressions vs. `bulbul:v3`:**
   - **Leading onset buzz on `What?!` (Astra A1):** `bulbul:v3` produces a crisp `427 ms` clip with word onset at `25 ms`, whereas Sarvam's latest TTS model stretches it to `2,080 ms` with **`1,360 ms` of `-22.67 dBFS` sustained buzz** before `"What?"` starts at `1,371 ms`.
   - **Zero-headroom peak clipping & closing-sound tag regression:** `bulbul:v3` kept **0 / 9** clips clipped (healthy peak headroom `-6.11` to `-0.19 dBFS`) and silently dropped `[LAUGH]`/`[/LAUGH]`, whereas Sarvam's latest TTS model hit **`0.00 dBFS` rail clipping on 3 / 9 clips** and speaks `[/LAUGH]` aloud as **`"By LA"`** (using the same `/` → `"by"` normalizer rule that renders `</b>` as `"less than by b greater than"`).
2. **Three shared / inherited defects still unfixed across both generations:**
   - Unsupported angle/HTML tags (`<calm>`, `<b>original</b>`) score **`160.0%` WER** on both models with zero API warnings.
   - Indian order code `#IND-2026-049` fails on both (`bulbul:v3` drops `D` → `"in"`; latest TTS transposes letters → `"I D N"` while stretching clip duration `2.36×` by spelling `demo@okicici` letter-by-letter).
   - Native Gujarati year `૨૦૨૬` (Neon NEON-1) produces the **character-for-character identical defect** (`"બે શૂન્ય બે છ"`) on both `bulbul:v3` and latest TTS — proving it lives in the shared Gujarati text normalizer and can be fixed once for both models.
3. **Streaming unlocks `-87.8%` TTS wait (`-73.8%` end-to-end Voice Agent caller wait) — with one missing transport:**
   - `POST /text-to-speech/stream` IS live for Sarvam's latest TTS model and slashes playable Time-to-First-Audio from **`1,744 ms` (REST) → `213 ms`** (`143 ms` WAV header, `213 ms` first playable PCM chunk), cutting total Voice Agent caller wait from **`2.07 s` → `0.54 s`** across English, Hindi, and Hinglish turns!
   - However, WebSocket TTS (`wss://api.sarvam.ai/text-to-speech/ws`) rejects Sarvam's latest TTS model with **status `400`**, whereas `bulbul:v3` on WebSocket achieves **`33 ms` warm TTFB** (`218 ms` cold including `184 ms` handshake) — blocking token-by-token LLM-to-TTS streaming on the expressive model.

---

## Capability Discovery (Live API Probe)

| Model / Endpoint | Transport | Status | Latency | Exact Finding & Request ID |
| --- | --- | --- | ---: | --- |
| `bulbul:v2` | `POST /text-to-speech` | **HTTP 400** (retired) | 151 ms | `"Model 'bulbul:v2' has been deprecated. Please use 'bulbul:v3' instead."` (`20261226_18df7f64-161d-47d0-945c-9350c23a386a`) |
| `bulbul:v3` | `POST /text-to-speech` | **HTTP 200** (active baseline) | 305–4,693 ms | Public GA baseline; 37 named speakers (`shubh`, `ishita`, `gokul`, `pooja`, ...). |
| `bulbul:v3` | `WSS /text-to-speech/ws` | **200 OK** (live) | **33 ms** warm TTFB | Supported with `send_completion_event=true` (`20261226_1aed0f84-c65c-4fd9-80df-0031dcadf68e`). |
| Sarvam's latest TTS model | `POST /text-to-speech` | **HTTP 200** (live) | 431–3,250 ms | Expressive model with emotion/sound tags and persona voices. |
| Sarvam's latest TTS model | `POST /text-to-speech/stream` | **HTTP 200** (live) | **207–222 ms** playable TTFB | Live chunked streaming; emits 44-byte streaming WAV header (`0xFFFFFFFF` sizes) at `137–148 ms`, first PCM chunk at `207–222 ms` (`20261226_19449c71-73ef-470c-b7c2-a276a5ffcff5`). |
| Sarvam's latest TTS model | `WSS /text-to-speech/ws` | **WS Error 400** (blocked) | 193 ms connect | Server accepts WS upgrade then returns error code `400`: `"model='Sarvam's latest TTS model' is not available on this endpoint. Use POST /text-to-speech or POST /text-to-speech/stream."` (`request_id: null`). |

---

## Benchmark 1: `bulbul:v3` vs. Sarvam's Latest TTS Model (Head-to-Head Scorecard)

All 8 required scenarios (9 rows, splitting Scenario 5 into **5a Hinglish** and **5b Tanglish**) were synthesized with **identical input text** and scored with **`saaras:v4`** (identical language + ASR mode per pair) plus a pure-Python **16-bit PCM DSP audit** (`22,050 Hz` mono, 10 ms RMS frames, `-45 dBFS` silence threshold, `> 600 ms` dead-air threshold, `|x| >= 0.999` clipping check, and ASR-aligned leading buzz detection). Six of nine pairs match the **exact same voice actor** (`shubh`, `ishita`, `gokul`, `pooja`) across both generations.

### 1A. Accuracy, Tag Leakage & Regression Scorecard

| # | Scenario (Lang) | Voices (`v3` → Latest) | `bulbul:v3` Adj WER / Leaks | Latest Adj WER / Leaks | `bulbul:v3` TTS ms | Latest TTS ms | Verdict & Key Behavioral Delta |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| **1** | Expressive tags `<happy>`, `[LAUGH]`, `<whisper>`, `[SIGH]`, `<sad>` (`hi-IN`) | `shubh` → `shubh_hi_stories_mixed` | 79.0% / **3 leaks** | **5.3% / 0 leaks** | 2,421 | **1,647** (`0.68×`) | **Improved:** `v3` reads all `<angle>` tags in Hindi (`लेस देन हैप्पी ग्रेटर देन`); latest performs all 5 tags cleanly and is 32% faster. |
| **2** | Closing sound tag trap `[/LAUGH]`, `</whisper>` (`en-IN`) | `ishita` → `aparna_en_companion` | 83.3% / **2 leaks** (`<whisper>`, `</whisper>`) | **16.7% / 1 leak** (`[/LAUGH]`) | 2,500 | **1,520** (`0.61×`) | **Partial improvement + new closing-sound regression:** `v3` spoke angle tags but dropped `[LAUGH]`/`[/LAUGH]`; latest fixes angle tags but speaks `[/LAUGH]` as **`"By LA"`** (0 warnings). |
| **3** | Unsupported tag + HTML trap `<calm>`, `<b>original</b>` (`en-IN`) *(fresh both)* | `ishita` → `aparna_en_companion` | 160.0% / **3 leaks** | 160.0% / **3 leaks** | 2,071 | **1,897** (`0.92×`) | **Same broken:** Both speak `<calm>`, `<b>`, `</b>` aloud with 0 warnings (`v3`: `"less than plush B"`; latest: `"less than by b"`, `13.36 s` vs `8.45 s` audio). |
| **4** | Indian order code + UPI `demo@okicici`, `#IND-2026-049` (`en-IN`) | `shubh` → `shubh_en_narration_gentle` | 23.2% / missed **`IND`** | 5.4% / missed **`IND`** | **2,600** | 3,152 (`1.21×`) | **Same broken (different failure modes):** `v3` dropped `D` (`IND` → `"in"`) in `11.1 s`; latest transposed `IND` → **`"I D N"`** and stretched clip to `26.2 s` spelling every letter of `demo@okicici`. |
| **5a** | Mixed-script Hinglish + tags (`hi-IN`) | `ishita` → `ishita_enhi_companion` | 58.8% / **2 leaks** | **0.0% / 0 leaks** | 2,146 | **1,243** (`0.58×`) | **Improved:** Latest eliminates `<happy>`/`<whisper>` spoken leaks (`0.0%` adj WER, `0.0%` CER) and runs 42% faster. |
| **5b** | Mixed-script Tanglish + tags (`ta-IN`) | `gokul` → `gokul_ta_narration` | 54.5% / **1+ leak** (`<happy>`, `[LAUGH]`→`"Left"`) | **0.0% / 0 leaks** | 2,066 | **1,439** (`0.70×`) | **Improved:** Latest achieves `0.0%` WER/CER, kills `[LAUGH]`→`"Left"` leak, removes a `739 ms` dead-air gap, and runs 30% faster. |
| **6** | Punctuation onset `What?!` (`en-IN`) | `ishita` → `aparna_en_companion` | **0.0%** / onset **25 ms** (clean) | 0.0% / onset **1,371 ms (BUZZ)** | **305** | 431 (`1.41×`) | **Confirmed new regression:** `v3` produces a crisp `427 ms` clip; latest produces **`1,360 ms` of `-22.67 dBFS` sustained buzz** before `"What?"` (`2,080 ms` clip). |
| **7** | Native Gujarati numerals `૧૨,૪૫૦`, `૨૦૨૬`, `350` (`gu-IN`) | `pooja` → `pooja_gu_conversational` | 62.5% / missed **`૨૦૨૬`** | 62.5% / missed **`૨૦૨૬`** | 2,009 | **1,567** (`0.78×`) | **Inherited shared defect:** Character-for-character identical transcript (`૨૦૨૬` → `"બે શૂન્ય બે છ"`) on both models! Latest is 22% faster with tighter leading silence (`20 ms` vs `249 ms`). |
| **8** | Long-form Hindi paragraph (5 sentences, 4 emotions, `[LAUGH]`) (`hi-IN`) | `shubh` → `shubh_hi_stories_mixed` | 30.3% / **4 leaks** | **6.1% / 0 leaks** | 4,693 | **3,250** (`0.69×`) | **Improved:** Latest eliminates all 4 angle-tag leaks, resolves `<excited>`→`<happy>` with a clean API warning, removes a `638 ms` dead-air gap, and saves `1,443 ms`. |
| — | **9-Scenario Aggregate** | **6/9 same actor** | **61.3% avg adj WER · 15 leaks** | **28.4% avg adj WER · 4 leaks** | **2,312 ms avg** | **1,794 ms avg (`-22.4%`)** | **4 Improved · 1 Partial (+closing-sound regression) · 3 Same Broken · 1 Confirmed Regression** |

> **Root-cause insight for Team Sarvam:** Comparing rows **2** and **3** side by side reveals the exact mechanism behind two separate bugs:
> - `bulbul:v3` silently drops `[...]` bracket tokens (including `[LAUGH]` and `[/LAUGH]`, except garbling `[LAUGH]` to `"Left"` once in Tamil), and verbalizes `/` in `</b>` as `"slash"`.
> - Sarvam's latest TTS model introduces bracket parsing for `[LAUGH]` AND changes the `/` verbalization rule to **`"by"`**. Because `[/LAUGH]` is not recognized as a closing tag, the normalizer strips only `UGH]` / brackets imperfectly and hands `/LA` to the `/` → `"by"` rule — producing **`"By LA"`** in row 2 and **`"less than by b greater than"`** in row 3!

---

### 1B. Acoustic & DSP Signal Audit (`bulbul:v3` vs. Latest TTS)

| # | Scenario | `v3` Dur (ms) | Latest Dur (ms) | `v3` RMS / Peak (dBFS) | Latest RMS / Peak (dBFS) | `v3` Clipped | Latest Clipped | `v3` Max Gap / Dead Air | Latest Max Gap / Dead Air | Leading Buzz (`v3` vs Latest) |
| --- | --- | ---: | ---: | --- | --- | ---: | ---: | --- | --- | --- |
| **1** | `expr-tags-hi` | 9,899 | 8,360 | `-13.42` / `-0.22` | `-15.75` / `-0.08` | 0 | 0 | 419 ms / 0 | 578 ms / 0 | None / None |
| **2** | `closing-tag-en` | 7,680 | 7,700 | `-19.96` / `-5.27` | `-16.49` / **`0.00`** | 0 | **2** (`0.0012%`) | 479 ms / 0 | 320 ms / 0 | None (24 ms) / None |
| **3** | `unsupported-html-en` | 8,448 | 13,360 | `-19.41` / `-4.04` | `-15.80` / `-0.29` | 0 | 0 | 399 ms / 0 | 359 ms / 0 | None (26 ms) / None (4 ms) |
| **4** | `order-upi-en` | 11,093 | 26,160 | `-12.91` / `-0.36` | `-15.85` / **`0.00`** | 0 | **1** (`0.0002%`) | 369 ms / 0 | 429 ms / 0 | None / None |
| **5a** | `codemix-hinglish` | 8,704 | 7,060 | `-19.91` / `-4.19` | `-14.91` / `-0.04` | 0 | 0 | 389 ms / 0 | 350 ms / 0 | None / None |
| **5b** | `codemix-tanglish` | 9,216 | 6,480 | `-19.18` / `-0.32` | `-15.43` / **`0.00`** | 0 | **1** (`0.0007%`) | **739 ms / 1 gap** (`408 ms` `0x0000`) | 299 ms / **0** | None / None |
| **6** | `punct-onset-en` | **427** | **2,080** | `-20.38` / `-6.11` | `-19.34` / `-0.92` | 0 | 0 | 60 ms / 0 | 120 ms / 0 | **Clean (`25 ms`)** vs **BUZZ (`1,371 ms`, `-22.67 dBFS`)** |
| **7** | `gujarati-numerals-gu` | 8,021 | 9,680 | `-18.99` / `-0.33` | `-15.72` / `-0.08` | 0 | 0 | 439 ms / 0 | 259 ms / 0 | None (lead 249 ms) / None (lead 20 ms) |
| **8** | `long-form-hi` | 23,225 | 25,980 | `-14.21` / `-0.19` | `-15.60` / `-0.03` | 0 | 0 | **638 ms / 1 gap** (`231 ms` `0x0000`) | 559 ms / **0** | None / None |

**Key Acoustic Takeaways:**
- **Loudness consistency improved, but peak headroom regressed:** `bulbul:v3` varied widely in loudness (`-20.38` to `-12.91 dBFS` RMS across voices) with generous headroom (`0 / 9` clips clipped). Sarvam's latest TTS model normalizes loudness tightly (`-15.85` to `-14.91 dBFS` on normal utterances), but runs right against digital full-scale (`0.00 dBFS` rail hits on **3 / 9** clips and peaks `> -0.10 dBFS` on **7 / 9** clips). Adding `~1 dB` limiter headroom before PCM16 quantization fixes this cleanly.
- **Dead-air gaps improved on this head-to-head set:** `bulbul:v3` had `> 600 ms` silence gaps in Tanglish (`739 ms`) and long-form Hindi (`638 ms`), both cleanly eliminated in the latest model (`299 ms` and `559 ms`), though separate multilingual stress testing (`docs/STRESS_NEON.md`) showed `> 600 ms` gaps can still occur in Kannada/Bengali expressive scripts.

---

## Benchmark 2: Voice Agent Streaming TTS TTFB vs. REST Latency

Earlier Voice Agent pipeline testing (`FINDINGS.md`) showed REST TTS (`1.33–2.72 s`) accounted for **>80% of total caller wait**, while `sarvam-105b-conversations` LLM replies took only `280–400 ms` (`330 ms` average).

We benchmarked **3 realistic Voice Agent turns** across all 3 personas (English Support Agent, Hindi Storyteller, Hinglish Coach) on **Sarvam's latest TTS model** comparing **`POST /text-to-speech/stream`** (HTTP chunked audio streaming, `wav`, `22,050 Hz`) directly against **`POST /text-to-speech`** (REST JSON + base64 WAV), plus **`bulbul:v3` WebSocket (`wss://api.sarvam.ai/text-to-speech/ws`)** on Turn 1 for a three-transport comparison.

### 2A. Paired Latest TTS Streaming vs. REST Results

| Turn (Persona / Lang / Chars) | Ref LLM (`105b-conv`) | Latest REST TTS | Stream 1st Byte (WAV hdr) | Stream 1st Playable PCM | Stream Total (Chunks) | Audio Dur | TTS Wait Saved | Caller Wait (REST → Stream) | Caller Wait Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Support Agent** (`en-IN`, 131 ch) | 400 ms | **2,128 ms** | 148 ms | **207 ms** | 1,229 ms (52 ch) | 13.44 s | **-1,921 ms (-90.3%)** | 2,528 ms → **607 ms** | **-76.0%** |
| **Storyteller** (`hi-IN`, 139 ch) | 310 ms | **1,618 ms** | 137 ms | **222 ms** | 1,169 ms (42 ch) | 10.74 s | **-1,396 ms (-86.3%)** | 1,928 ms → **532 ms** | **-72.4%** |
| **Hinglish Coach** (`hi-IN`, 125 ch) | 280 ms | **1,486 ms** | 145 ms | **210 ms** | 958 ms (33 ch) | 8.56 s | **-1,276 ms (-85.9%)** | 1,766 ms → **490 ms** | **-72.3%** |
| **3-Turn Average (Latest TTS)** | **330 ms** | **1,744 ms** | **143 ms** | **213 ms** | **1,119 ms** | **10.91 s** | **-1,531 ms (-87.8%)** | **2,074 ms → 543 ms** | **-73.8%** |

### 2B. Three-Transport Comparison on Turn 1 (`va-en-support-1`)

| Model & Transport | Handshake / Headers | First Playable Audio (TTFB) | Total Audio Delivery | Audio Dur | Caller Wait (w/ 400 ms LLM) | TTS Share of Wait | Request ID |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Latest TTS · **REST** (`POST /text-to-speech`) | — | **2,128 ms** | 2,128 ms | ~13.4 s | **2,528 ms** | **84.2%** | `20261226_92d02edc-6a89-4673-ba42-0a8e82c5a381` |
| Latest TTS · **HTTP Stream** (`POST /text-to-speech/stream`) | 148 ms (44B WAV hdr) | **207 ms** | **1,229 ms** (52 chunks) | 13.44 s | **607 ms** | **34.1%** | `20261226_19449c71-73ef-470c-b7c2-a276a5ffcff5` |
| Latest TTS · **WebSocket** (`WSS /text-to-speech/ws`) | 193 ms connect | **Blocked (WS Error 400)** | — | — | — | — | `null` (not available on WS) |
| `bulbul:v3` · **WebSocket** (`WSS /text-to-speech/ws`) | 184 ms connect | **33 ms** warm (**218 ms** cold) | 2,299 ms (31 chunks) | 10.63 s | **433 ms** warm (618 ms cold) | **7.6%** warm | `20261226_1aed0f84-c65c-4fd9-80df-0031dcadf68e` |

### Key Streaming Engineering Findings

1. **Moving Voice Agents from REST to `POST /text-to-speech/stream` is an instant `-73.8%` end-to-end caller-wait win:** TTS drops from **`84.1%`** of caller wait (`2.07 s` total) to **`39.2%`** (`0.54 s` total) with **zero loss of expressiveness** (`<happy>`, `<fear>`, `[SIGH]`, `<whisper>`, `[LAUGH]` all streamed cleanly at `~0.10×` real-time factor). Even **total completion time** (`1,119 ms` avg) was **`35.8%` faster than REST** (`1,744 ms` avg) because chunked binary streaming avoids full-clip server buffering and base64 JSON encoding.
2. **Concrete Beta Tester Finding — Latest TTS lacks WebSocket support (WS Error `400`):** Opening `wss://api.sarvam.ai/text-to-speech/ws` with Sarvam's latest TTS model completes the TLS/WS handshake in `193 ms` and then immediately errors with code `400` (`"not available on this endpoint"`). By contrast, `bulbul:v3` over a warm WebSocket delivers its first audio chunk in **`33 ms`** after `send()`. Enabling WebSocket streaming for the latest expressive model would allow incremental token-by-token LLM → TTS piping without paying per-sentence HTTP setup (`~213 ms` per chunk).
3. **DX Finding — Streaming WAV `0xFFFFFFFF` Header vs. First Playable PCM:** With `output_audio_codec="wav"`, `POST /text-to-speech/stream` flushes a 44-byte RIFF header (`riff_size=0xFFFFFFFF`, `data_size=0xFFFFFFFF`) at `137–148 ms`, then streams the first actual PCM16 audio bytes `59–85 ms` later (`207–222 ms`). Teams measuring only HTTP response-header TTFB underreport real audio latency by `~70 ms`, and apps persisting streamed WAV clips to disk must patch the 8 header size bytes (or use `mp3`/`linear16`).

---

## Concrete Recommendations for Team Sarvam

| Priority | Component | Actionable Fix |
| --- | --- | --- |
| **P0** | Latest TTS · Text Normalizer | Strip unknown `<...>` / `[...]` / HTML tags and closing sound tags (`[/LAUGH]`, `[/SIGH]`) before synthesis, and report them in `warnings` (and `x-tts-warnings` on `/stream`). Decouple closing-tag `/` from the `/` → `"by"` pronunciation rule. |
| **P0** | Latest TTS · Acoustic Onset | Add a duration/phoneme guard against sustained pre-word onset buzz on short exclamations (`What?!` regressed from `25 ms` onset on `bulbul:v3` to `1,371 ms` buzz on latest TTS). |
| **P1** | Shared TTS · Text Normalizer | Fix alphanumeric code spelling (`IND-2026-049`: dropped `D` on `v3`, transposed `I D N` on latest) and 4-digit Gujarati native years (`૨૦૨૬` → year reading matching Hindi/Bengali, fixing both `bulbul:v3` and latest in one change). |
| **P1** | Latest TTS · Audio Mastering | Reserve `~1.0 dB` peak headroom before PCM16 quantization so clips stop hitting `0.00 dBFS` rail clipping (`3 / 9` clipped vs. `0 / 9` on `bulbul:v3`). |
| **P1** | Latest TTS · Realtime Transport | Enable `wss://api.sarvam.ai/text-to-speech/ws` for the latest expressive model (closing the gap between `213 ms` per-turn HTTP stream and `33 ms` warm WebSocket TTFB), and document the `0xFFFFFFFF` streaming WAV header caveat in `/text-to-speech/stream` docs. |

---

## Reproducibility & Saved Clip Inventory

Run offline re-export (0 API calls) from `backend/`:

```bash
.venv/bin/python scripts/bench_baseline_vs_latest.py --phase export
```

Run live phases (requires `.env.local` with `SARVAM_API_KEY` and `SARVAM_TTS_MODEL`; checkpointed under `backend/data/comparison/` with hard 25-call cap):

```bash
.venv/bin/python scripts/bench_baseline_vs_latest.py --phase all
```

All 25 comparison & streaming WAV clips are saved in `backend/data/clips/` inside this worktree (`feat/p1-neon-baseline-and-streaming`):
- **Benchmark 1 `bulbul:v3` (9 WAVs):** `4a8cc9df...wav` (`expr-tags-hi`), `bcf0a7fb...wav` (`closing-tag-en`), `47673ee4...wav` (`unsupported-html-en`), `5fd678dc...wav` (`order-upi-en`), `aa44a00a...wav` (`codemix-hinglish`), `d4978628...wav` (`codemix-tanglish`), `0bf64927...wav` (`punct-onset-en`), `5ac04e89...wav` (`gujarati-numerals-gu`), `1176012b...wav` (`long-form-hi`).
- **Benchmark 1 Latest TTS (9 WAVs, 1 fresh + 8 copied from saved evidence):** `e5ee6323...wav` (`unsupported-html-en`, fresh), `2dd58b02...wav`, `4b97ad8e...wav`, `cb790249...wav`, `62027f55...wav`, `bbeef341...wav`, `65c5c443...wav`, `bdf60b43...wav`, `13a65482...wav`.
- **Benchmark 2 Streaming & REST (7 WAVs):** `2150986c...wav` & `15393f66...wav` (EN Support Stream/REST), `0661d665...wav` & `7977b636...wav` (HI Storyteller Stream/REST), `5f8b8ed7...wav` & `91584860...wav` (HI Hinglish Stream/REST), `399dab62...wav` (`bulbul:v3` WS Turn 1).
