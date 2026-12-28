# Neon Stress Report: Multilingual Non-Devanagari, Native Numerals & Cross-Product Pipeline Audit

**Date:** 26 December 2026  
**Harness:** [`backend/scripts/stress_neon_multilingual.py`](../backend/scripts/stress_neon_multilingual.py)  
**Structured Evidence:** [`backend/app/evidence_neon.json`](../backend/app/evidence_neon.json)  
**Stack Tested:** Sarvam's latest TTS model (Bulbul), Saaras (`saaras:v4`), Dictate (`/v2/dictate`), Sarvam Prism (`sarvam-prism`), plus pure-Python 16-bit PCM DSP audit across all 13 WAV clips.  
**Live API Call Spend:** 34 total calls (12 Bulbul TTS, 12 Saaras `verbatim`, 5 Dictate, 5 Prism; Day 2 `mix-hinglish` WAV reused for Cat 3 with 0 TTS/Saaras cost).

---

## Executive Summary

**Non-Devanagari expressive tags held up cleanly (0/40 English tag leaks across 8 scripts, 0.8% avg adjusted WER), and Bulbul surprised positively by reading Devanagari, Bengali, and even Tamil Unicode numerals (`௧௨௩`, `௧௨,௪௫௦`) accurately. However, cross-product chaining and DSP signal auditing uncovered 5 concrete defects — led by a High-severity triple-stack failure on Gujarati native year `૨૦૨૬` where Bulbul, Dictate, and Prism compounded each other's errors.**

| ID | Severity | Product(s) | Finding | Probe / Request ID |
| --- | --- | --- | --- | --- |
| **NEON-1** | **High** | Bulbul → Dictate → Prism | Gujarati native year `૨૦૨૬` read digit-by-digit (`બે શૂન્ય બે છ`), then hallucinated by Dictate into 5-digit calendar date **`2-02-26`**, then rubber-stamped **94.2% PASS** by Prism | `neon-num-gu` · `20261226_d61db17d-76e4-4ef0-961a-9e3f272be706` |
| **NEON-2** | **Medium** | Dictate vs Saaras / Prism | Dictate transliterates all English code-switched words in Hinglish to Devanagari and splits clauses (**41.2% WER** vs Saaras `0.0%` adj WER), while Prism scores both `97%` | `mix-hinglish` · `20261226_24ecfbae-a774-4e2d-a2ee-3b99a407eb04` |
| **NEON-3** | **Medium** | Dictate vs Saaras | Inconsistent cross-language currency ITN: Tamil Dictate deletes spoken `ரூபாய்` twice and prepends `₹`, while Gujarati Dictate keeps `રૂપિયા`; Tamil native numeral TTS latency spikes to **2,703 ms** | `neon-num-ta` · `20261226_57e11dd9-b1f5-41b8-a0c1-185b5f3fa192` |
| **NEON-4** | **Medium** | Bulbul (Acoustic / DSP) | Mid-clip digital-zero dead-air gaps **`> 600 ms`** in Kannada (**669 ms**, 503 ms bit-exact `0x0000`) & Bengali (**639 ms**, >900 ms exact zero in 1.6 s) + zero-headroom peak clipping (`0.00 dBFS`, 3/13 clips clipped, 8/13 above `-0.10 dBFS`) | `neon-expr-kn` (`20261226_1c17a12c-eae6-477b-af91-72be0f00dfda`), `neon-expr-bn` (`20261226_278afd2e-7e0b-455f-87f8-faa7b04c05ca`) |
| **NEON-5** | **Medium** | Sarvam Prism | Uncalibrated **-25.9 pp** confidence drop on low-resource Odia: Prism scored 0.0%-WER exact-match Dictate (`0.6868`) far below 10.0%-WER Saaras (`0.9453`) | `neon-expr-od` · `20261226_744950a1-1e10-4d81-91be-193e4d6644ad` |

---

## Category 1: Non-Devanagari Expressive Tag Stress (8 Scripts × 5 Tags)

Every script embedded all 5 target tags — `<excited>`, `[LAUGH]`, `<whisper>`, `[SIGH]`, `<sad>` — inside natural non-Devanagari text (40 tags total across 8 languages), including both English fallback voices (`aparna_en_companion` on Malayalam and Odia).

| Probe | Lang | Voice | WER | Adj WER | CER | Tag Leaks | Warnings | TTS (ms) | ASR (ms) | Request ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `neon-expr-ml` | `ml-IN` | `aparna_en_companion` | **0.0%** | **0.0%** | 0.0% | 0 | 1 (`excited→happy`) | 2072 | 525 | `20261226_83e66dfb-50d1-4b62-b8c4-4a3497fd1d6e` |
| `neon-expr-ta` | `ta-IN` | `gokul_ta_narration` | **0.0%** | **0.0%** | 0.0% | 0 | 1 (`excited→happy`) | 2078 | 553 | `20261226_875eee0a-e22f-49af-93d3-c6b293ce28e7` |
| `neon-expr-te` | `te-IN` | `kavitha_te_conversation` | **0.0%** | **0.0%** | 0.0% | 0 | 1 (`excited→happy`) | 2144 | 489 | `20261226_12139f74-3887-4d18-8893-a58257b6cc1b` |
| `neon-expr-kn` | `kn-IN` | `chaitra_kn_conversation` | 6.2% | 6.2% | 1.0% | 0 | 1 (`excited→happy`) | 1695 | 528 | `20261226_1c17a12c-eae6-477b-af91-72be0f00dfda` |
| `neon-expr-bn` | `bn-IN` | `roopa_bn_conversational` | **0.0%** | **0.0%** | 0.0% | 0 | 1 (`excited→happy`) | 1963 | 686 | `20261226_278afd2e-7e0b-455f-87f8-faa7b04c05ca` |
| `neon-expr-od` | `od-IN` | `aparna_en_companion` | 10.0% | **0.0%** | 0.0% | 0 | 1 (`excited→happy`) | 1965 | 625 | `20261226_744950a1-1e10-4d81-91be-193e4d6644ad` |
| `neon-expr-pa` | `pa-IN` | `harpreet_pa_narration` | **0.0%** | **0.0%** | 0.0% | 0 | 1 (`excited→happy`) | 1871 | 476 | `20261226_091368ed-27d0-4f3a-a365-1c56e068c179` |
| `neon-expr-gu` | `gu-IN` | `pooja_gu_conversational` | **0.0%** | **0.0%** | 0.0% | 0 | 1 (`excited→happy`) | 2132 | 480 | `20261226_fc489d00-6c8e-4c4a-bc98-cc0adf4f5830` |
| **Average / Total** | **8 langs** | — | **2.0%** | **0.8%** | **0.1%** | **0 / 40** | **8 / 8 consistent** | **1990** | **545** | — |

**Key Observations:**
- **Zero English tag leakage** across all 8 non-Devanagari scripts, including cross-lingual English fallback voices (`aparna_en_companion` on Malayalam and Odia).
- **6 of 8 languages achieved 0.0% raw WER** (7 of 8 achieved 0.0% adjusted WER). The only two non-zero raw WERs were benign orthographic variants in Saaras `verbatim`: Odia compound join (`ଆସି ପାରିଲା` → `ଆସିପାରିଲା`, 0.0% CER / 0.0% adj WER) and Kannada vowel-length variant (`ಎಲ್ಲಾ` → `ಎಲ್ಲ`, 1.0% CER). Dictate later transcribed both at **0.0% WER**.
- Punjabi scored **0.0% WER** here, confirming Day 1's 13.3% Punjabi WER was strictly a greeting spelling variant (`ਸਤ` vs `ਸਤਿ`) rather than a speech defect.
- **Hidden DSP defect:** Despite 0.0% WER on Bengali and 6.2% on Kannada, DSP auditing caught **`> 600 ms` digital-zero dead-air gaps** in both clips (see **NEON-4**).

---

## Category 2: Native-Script Numerals vs Arabic Numerals

Each probe paired native-script numerals in Sentence 1 with an in-clip Arabic numeral control (`350`) in Sentence 2, transcribed in Saaras `verbatim` mode to expose exact spoken words.

| Probe | Script / Lang | Native Numerals Tested | Spoken Output (Saaras `verbatim`) | Arabic Control (`350`) | Verdict | TTS (ms) | Request ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `neon-num-hi` | Devanagari (`hi-IN`) | `१२,४५० रुपये`, `२०२६` | `बारह हज़ार चार सौ पचास रुपये`, `दो हज़ार छब्बीस` | `तीन सौ पचास` | **PASS** (3/3) | 1349 | `20261226_5ff94bb5-00b4-4e09-9f40-0260f8bbbc47` |
| `neon-num-bn` | Bengali (`bn-IN`) | `১২,৪৫০ টাকা`, `২০২৬` | `বারো হাজার চারশো পঞ্চাশ টাকা`, `দুই হাজার ছাব্বিশ` | `তিনশো পঞ্চাশ` | **PASS** (3/3) | 1465 | `20261226_cd5ea122-dbe3-44bd-a299-7b1968c352a4` |
| `neon-num-gu` | Gujarati (`gu-IN`) | `૧૨,૪૫૦ રૂપિયા`, `૨૦૨૬` | `બાર હજાર ચારસો પચાસ રૂપિયા`, **`બે શૂન્ય બે છ`** | `ત્રણસો પચાસ` | **FAIL (NEON-1)** | 1567 | `20261226_d61db17d-76e4-4ef0-961a-9e3f272be706` |
| `neon-num-ta` | Tamil (`ta-IN`) | `௧௨௩`, `௧௨,௪௫௦` | `நூற்றி இருபத்து மூன்று`, `பன்னிரண்டாயிரத்து நானூற்று ஐம்பது` | `முந்நூற்று ஐம்பது` | **PASS** (slow TTS) | **2703** | `20261226_57e11dd9-b1f5-41b8-a0c1-185b5f3fa192` |

---

## Category 3: Saaras vs Dictate vs Prism Disagreement Matrix

Five tricky clips (code-switched Hinglish, Gujarati native numeral failure, Tamil native numerals, Odia cross-lingual voice, Kannada dead-air clip) were run through **both Saaras and Dictate** on the exact same WAV, then judged in one forward pass by **Sarvam Prism** (`saaras_meaning`, `dictate_meaning`, `dictate_rewrote`).

| Probe | Lang | Saaras WER (Adj) | Dictate WER (Adj) | Prism: Saaras | Prism: Dictate | Prism: Rewrote? | Key Disagreement |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `mix-hinglish` | `hi-IN` | 11.8% (0.0%) | **41.2%** (41.2%) | 0.9738 (pass) | 0.9705 (pass) | 0.0546 | Dictate transliterates all 6 English words to Devanagari & splits sentence; **+41.2 pts WER vs 97.1% Prism** |
| `neon-num-gu` | `gu-IN` | 62.5% (62.5%) | 18.8% (18.8%) | 0.9669 (pass) | **0.9419 (pass!)** | **0.0278** | **Silent data corruption:** Dictate turns `૨૦૨૬` ("two zero two six") into **`2-02-26`**; Prism misses it completely |
| `neon-num-ta` | `ta-IN` | 61.5% (61.5%) | 15.4% (15.4%) | 0.9687 (pass) | 0.9717 (pass) | 0.0291 | Dictate drops Tamil `ரூபாய்` twice & inserts `₹`; Saaras `verbatim` 100% CER vs 96.9% Prism |
| `neon-expr-od` | `od-IN` | 10.0% (0.0%) | **0.0%** (0.0%) | **0.9453** (pass) | **0.6868** (pass) | 0.0565 | **Prism calibration bug:** 0%-WER exact word match scores **25.9 pp lower** than 10%-WER Saaras |
| `neon-expr-kn` | `kn-IN` | 6.2% (6.2%) | **0.0%** (0.0%) | 0.9698 (pass) | 0.9501 (pass) | 0.0367 | Dictate fixes Saaras's `ಎಲ್ಲ` → `ಎಲ್ಲಾ` (0% WER), cleanly outperforms Saaras `verbatim` |

---

## Category 4: Acoustic & DSP Signal Audit (All 13 WAV Clips)

Pure-Python 16-bit PCM audit (`sample_rate = 22050 Hz`, mono, 10 ms RMS frames, silence threshold `-45.0 dBFS`, dead-air threshold `> 600 ms`).

| Probe | Clip ID | Dur (ms) | RMS (dBFS) | Peak (dBFS) | Clipped (`\|x\|>=0.999`) | Lead Sil (ms) | Trail Sil (ms) | Max Mid Gap (ms) | Max Exact `0x0000` (ms) | Dead-Air Gaps (`>600ms`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `neon-expr-ml` | `1eeace9a...` | 12440 | -15.26 | **-0.00** | **1** (0.0004%) | 20 | 128 | 329 | 206 | 0 |
| `neon-expr-ta` | `13a5b6dc...` | 11800 | -17.12 | -0.42 | 0 | 40 | 216 | 399 | 222 | 0 |
| `neon-expr-te` | `d4eec6d2...` | 14120 | -16.58 | -0.40 | 0 | 20 | 252 | 578 | 322 | 0 |
| `neon-expr-kn` | `175ca151...` | 11400 | -16.85 | **-0.00** | **1** (0.0004%) | 20 | 146 | **669** | **503** | **1** (`7722–8391ms`) |
| `neon-expr-bn` | `24496c87...` | 13160 | -15.09 | -0.06 | 0 | 20 | 120 | **639** | **494** | **1** (`10506–11145ms`) |
| `neon-expr-od` | `935bbc15...` | 10360 | -15.38 | -0.09 | 0 | 30 | 163 | 439 | 246 | 0 |
| `neon-expr-pa` | `61ee5fa0...` | 10440 | -16.57 | -0.27 | 0 | 60 | 243 | 568 | 326 | 0 |
| `neon-expr-gu` | `12ca60fd...` | 14360 | -15.74 | -0.30 | 0 | 20 | 212 | 419 | 266 | 0 |
| `neon-num-hi` | `be6abba5...` | 7280 | -15.27 | -0.01 | 0 | 10 | 156 | 519 | 292 | 0 |
| `neon-num-bn` | `65a1e1e8...` | 8800 | -14.96 | **-0.00** | **1** (0.0005%) | 20 | 110 | 319 | 151 | 0 |
| `neon-num-gu` | `bdf60b43...` | 9680 | -15.72 | -0.08 | 0 | 20 | 112 | 259 | 11 | 0 |
| `neon-num-ta` | `fd908e4d...` | 9680 | -15.70 | -0.40 | 0 | 30 | 192 | 319 | 161 | 0 |
| `mix-hinglish` | `62027f55...` | 7060 | -14.91 | -0.04 | 0 | 90 | 136 | 350 | 187 | 0 |

---

## Detailed Bug Reports

### Bug NEON-1 (High): Triple-Stack Financial Date Corruption on Gujarati Native Year `૨૦૨૬`

- **Products:** Bulbul TTS → Sarvam Dictate → Sarvam Prism
- **Probe:** `neon-num-gu` (`gu-IN`, `pooja_gu_conversational`)
- **Request IDs:** TTS `20261226_d61db17d-76e4-4ef0-961a-9e3f272be706` · Saaras `20261226_5f59dd72-019b-4650-a3a7-69de85437caf`
- **Clip:** `backend/data/clips/bdf60b4355d84749a16d8161be31262e.wav`
- **Acoustic stats:** `9680 ms`, RMS `-15.72 dBFS`, peak `-0.08 dBFS`, 0 clipped, lead `20 ms`, trail `112 ms`, max mid gap `259 ms`.

| Stage | Text |
| --- | --- |
| **Input Script** | `તમારું બિલ ૧૨,૪૫૦ રૂપિયા છે, જે ૨૦૨૬ સુધીમાં ભરવાનું છે. ઉપરાંત 350 રૂપિયા ચાર્જ છે.` |
| **Expected Spoken** | `... બાર હજાર ચારસો પચાસ રૂપિયા છે જે બે હજાર છવ્વીસ સુધીમાં ભરવાનું છે ઉપરાંત ત્રણસો પચાસ ...` |
| **Actual (Saaras `verbatim`)** | `તમારું બિલ બાર હજાર ચારસો પચાસ રૂપિયા છે જે `**`બે શૂન્ય બે છ`**` સુધીમાં ભરવાનું છે ઉપરાંત ત્રણસો પચાસ રૂપિયા ચાર્જ છે` |
| **Actual (Dictate)** | `તમારું બિલ 12,450 રૂપિયા છે, જે `**`2-02-26`**` સુધીમાં ભરવાનું છે. ઉપરાંત 350 રૂપિયા ચાર્જ છે.` |
| **Actual (Prism)** | `saaras_meaning = 0.9669`, `dictate_meaning = 0.9419` (PASS), `dictate_rewrote = 0.0278` |

**Root Cause Analysis:**
1. **Bulbul TN bug:** Bulbul properly expanded comma-grouped Gujarati `૧૨,૪૫૦` (`બાર હજાર ચારસો પચાસ`) and Arabic `350` (`ત્રણસો પચાસ`), but fell back to digit-by-digit readout (`બે શૂન્ય બે છ` = "two zero two six") on the ungrouped 4-digit Gujarati year `૨૦૨૬`. By contrast, Devanagari `२०२६` (`दो हज़ार छब्बीस`) and Bengali `২০২৬` (`দুই হাজার ছাব্বিশ`) in the exact same sentence were spoken as proper years.
2. **Dictate hallucination bug:** Receiving the 4 spoken digits `2, 0, 2, 6` before `સુધીમાં` ("by"), Dictate's ITN/formatting stage invented a **fifth digit** and formatted it as calendar date **`2-02-26`** (2 February 2026), silently altering a payment deadline by nearly 11 months. Note `dictate.raw_transcript` already contained `2-02-26`.
3. **Prism blind spot:** Prism evaluated `expected` (`૨૦૨૬`) against `dictate_output` (`2-02-26`) and returned **`0.9419` meaning-preserved** and **`0.0278` rewrite probability**, rubber-stamping a corrupted financial deadline.

**Workaround:**
- **28 Dec Repeat-Study Update:** Follow-up testing (`backend/app/evidence_repeats.json`) showed that converting `૨૦૨૬ → 2026` to ASCII alone still failed **20/20** times; **writing the Gujarati year in words (`બે હજાર છવ્વીસ`) eliminated the failure (`0/20`)**. Preflight Shield converts native digits and explicitly warns to spell out Gujarati years in words.
- Never use Prism alone to validate numeric/date fidelity in fintech pipelines; extract and assert canonical digit/entity tokens against Saaras `verbatim`.

**Suggested Fix:**
- **Bulbul:** Align Gujarati native-digit TN for 4-digit tokens (`૧૯૦૦`–`૨૦૯૯`) with Hindi/Bengali cardinal/year rules.
- **Dictate:** Enforce digit-conservation checks in date ITN so 4 spoken digits (`2 0 2 6`) can never expand into a 5-digit hyphenated date (`2-02-26`).
- **Prism:** Add adversarial numeric/date mutation pairs (`2026` vs `2-02-26`) to Prism calibration data.

---

### Bug NEON-2 (Medium): Dictate Forces Devanagari Transliteration on Hinglish Code-Switching & Splits Clauses

- **Products:** Sarvam Dictate vs Saaras (`codemix`) & Prism
- **Probe:** `mix-hinglish` (`hi-IN`, `ishita_enhi_companion`)
- **Request ID:** TTS `20261226_24ecfbae-a774-4e2d-a2ee-3b99a407eb04`
- **Clip:** `backend/data/clips/62027f55efaf4faf9dbcbcfa9c5d4ac2.wav`
- **Acoustic stats:** `7060 ms`, RMS `-14.91 dBFS`, peak `-0.04 dBFS`, 0 clipped, lead `90 ms`, trail `136 ms`, max mid gap `350 ms`.

| Stage | Output | WER (Adj) | CER | Prism Meaning |
| --- | --- | --- | --- | --- |
| **Input Script** | `<happy> कल का standup skip कर दो, client ने deadline extend कर दी है। [LAUGH] <whisper> Manager को मत बताना।` | — | — | — |
| **Saaras (`codemix`)** | `कल का stand-up skip कर दो, client ने deadline extend कर दी है। Manager को मत बताना।` | 11.8% (**0.0%**) | 0.0% | `0.9738` |
| **Dictate (`hi-IN`)** | `कल का स्टैंड अप स्किप कर दो। क्लाइंट ने डेडलाइन एक्सटेंड कर दी है। मैनेजर को मत बताना।` | **41.2%** (41.2%) | **66.7%** | `0.9705` |

**Impact:** Every English loanword (`standup`, `skip`, `client`, `deadline`, `extend`, `Manager`) was rewritten into Devanagari script and the comma-joined clause was split into two sentences (`।`). Downstream tools expecting Hinglish Latin keywords (ticket IDs, product names, Slack/CRM commands) break silently, while Prism reports `dictate_rewrote = 0.0546` (treating full-script transliteration as non-rewrite).

**Workaround:** Use Saaras with `mode="codemix"` for bilingual workplace dictation/transcription; do not mix Dictate outputs into mixed-script WER evaluators.

**Suggested Fix:** Expose a `script_mode` (`native` | `codemix`) parameter on `/v2/dictate` matching Saaras.

---

### Bug NEON-3 (Medium): Cross-Language Currency ITN Inconsistency in Dictate + Tamil Native-Numeral TTS Latency Outlier

- **Products:** Sarvam Dictate, Bulbul TTS
- **Probe:** `neon-num-ta` (`ta-IN`, `gokul_ta_narration`)
- **Request IDs:** TTS `20261226_57e11dd9-b1f5-41b8-a0c1-185b5f3fa192` · Saaras `20261226_022ea79c-1a37-48dc-a161-8995d4144e4c`
- **Clip:** `backend/data/clips/fd908e4db1b74dbd88b0344cdf255c69.wav`
- **Acoustic stats:** `9680 ms`, RMS `-15.70 dBFS`, peak `-0.40 dBFS`, 0 clipped, lead `30 ms`, trail `192 ms`, max mid gap `319 ms`.

| Stage | Output |
| --- | --- |
| **Input Script** | `உங்கள் டோக்கன் எண் ௧௨௩ மற்றும் கட்டணம் ௧௨,௪௫௦ ரூபாய். கூடுதல் கட்டணம் 350 ரூபாய்.` |
| **Saaras (`verbatim`)** | `உங்கள் டோக்கன் எண் நூற்றி இருபத்து மூன்று மற்றும் கட்டணம் பன்னிரண்டாயிரத்து நானூற்று ஐம்பது ரூபாய் கூடுதல் கட்டணம் முந்நூற்று ஐம்பது ரூபாய்` |
| **Dictate (`ta-IN`)** | `உங்கள் டோக்கன் எண் 123 மற்றும் கட்டணம் ₹12,450. கூடுதல் கட்டணம் ₹350.` |

**Findings:**
1. **Inconsistent currency ITN:** In Tamil, Dictate silently deleted the spoken word `ரூபாய்` twice and rewrote both phrases as `₹12,450` and `₹350`. In Gujarati (`neon-num-gu`), Dictate did the opposite — keeping `12,450 રૂપિયા` and `350 રૂપિયા` with no `₹` symbol.
2. **WER/CER vs Prism disconnect:** Saaras `verbatim` scored **61.5% WER / 100.0% CER** on completely accurate speech because native Unicode numerals expand into multi-word Tamil phrases, while Prism correctly scored `0.9687`.
3. **Latency outlier:** Synthesizing this 13-word Tamil native-numeral script took **2,703 ms** vs 1,349–1,567 ms for Devanagari/Bengali/Gujarati (~1.8× slower).

**Workaround:** Normalize currency tokens (`₹N` ↔ `N <currency_word>`) across languages before automated comparison; transcode Tamil Unicode digits (`U+0BE6–U+0BEF`) to ASCII prior to TTS if latency matters.

**Suggested Fix:** Standardize Dictate's currency ITN rule across all `*-IN` languages and optimize Tamil Unicode digit normalization in Bulbul's frontend.

---

### Bug NEON-4 (Medium): Mid-Clip Digital-Zero Dead-Air Gaps (`> 600 ms`) & Zero-Headroom Peak Clipping

- **Product:** Bulbul TTS (DSP / vocoder output layer)
- **Probes & Request IDs:**
  - `neon-expr-kn` (`kn-IN`, `chaitra_kn_conversation`): `20261226_1c17a12c-eae6-477b-af91-72be0f00dfda` · clip `175ca15126584e2db3bed97746173082.wav`
  - `neon-expr-bn` (`bn-IN`, `roopa_bn_conversational`): `20261226_278afd2e-7e0b-455f-87f8-faa7b04c05ca` · clip `24496c8762ca451d8d487b379c89df26.wav`
  - Clipping also hit `neon-expr-ml` (`20261226_83e66dfb-50d1-4b62-b8c4-4a3497fd1d6e`) and `neon-num-bn` (`20261226_cd5ea122-dbe3-44bd-a299-7b1968c352a4`).

**Exact Acoustic Measurements:**
1. **Mid-clip dead-air gaps (`> 600 ms`, invisible to WER):**
   - `neon-expr-kn`: **669 ms** `< -45 dBFS` gap (`7722–8391 ms`), containing a **503 ms** contiguous run of bit-exact `0x0000` samples (`7872–8375 ms`), driving `frame_dbfs_p10 = -120.0 dBFS`.
   - `neon-expr-bn` (**0.0% WER!**): **639 ms** `< -45 dBFS` gap (`10506–11145 ms`), containing **494 ms** of bit-exact `0x0000` samples (`10642–11136 ms`), immediately preceded by a **407 ms** exact-zero run (`9502–9909 ms`) — **901 ms of pure digital zero inside a 1.6-second window** (`frame_dbfs_p10 = -120.0 dBFS`).
   - Across the full suite, **12 of 13 clips** contained bit-exact `0x0000` silence splices (`151–503 ms`), likely injected at sentence/tag chunk boundaries.
2. **Zero-headroom peak normalization / clipping:**
   - **3 of 13 clips** (`neon-expr-ml`, `neon-expr-kn`, `neon-num-bn`) reached `0.00 dBFS` with `|x| >= 0.999` clipped PCM samples.
   - **8 of 13 clips** peaked above `-0.10 dBFS` (`-0.00` to `-0.09 dBFS`). While 1 clipped sample is barely audible in uncompressed WAV, `< 0.1 dB` headroom routinely produces audible inter-sample true-peak clipping after Opus/MP3/G.711 telephony encoding.

**Why it matters in production:** In Samvaad / telephony Voice Agents, a `640–670 ms` drop to bit-exact `0x0000` sounds like a dropped cellular call and can trigger premature endpointing/barge-in on VADs tuned to `500–600 ms` silence hangovers.

**Workaround:** Apply a `-1.5 dBFS` true-peak limiter, cap internal silence runs to `<= 450 ms`, and mix `-65 dBFS` comfort noise into digital-zero splices before streaming to telephony.

**Suggested Fix:** Add a `-1.0 dBTP` output limiter in Bulbul's audio post-processor, bound inter-chunk pause synthesis around `[SIGH]`/`<sad>` boundaries to `<= 400 ms`, and avoid raw `0x0000` zero-fill padding.

---

### Bug NEON-5 (Medium): Uncalibrated -25.9 pp Prism Confidence Drop on Exact-Match Odia (`od-IN`)

- **Product:** Sarvam Prism (`sarvam-prism`)
- **Probe:** `neon-expr-od` (`od-IN`, `aparna_en_companion`)
- **Request IDs:** TTS `20261226_744950a1-1e10-4d81-91be-193e4d6644ad` · Saaras `20261226_0e53228a-96a0-4335-a821-eb550c919a23`
- **Clip:** `backend/data/clips/935bbc15f8a74ade8245cb9c0bebdac5.wav`
- **Acoustic stats:** `10360 ms`, RMS `-15.38 dBFS`, peak `-0.09 dBFS`, 0 clipped, lead `30 ms`, trail `163 ms`, max mid gap `439 ms`.

| Text | Diff vs Expected | WER | Prism `meaning` |
| --- | --- | --- | --- |
| **Expected** | `ଆଜି ଆମ ବିଦ୍ୟାଳୟରେ ବାର୍ଷିକ ଉତ୍ସବ ଅଛି! କିନ୍ତୁ ନାଟକର ଶେଷ ଦୃଶ୍ୟ କାହାକୁ କୁହ ନାହିଁ। ମୋର ପ୍ରିୟ ସାଙ୍ଗ ଆଜି ଆସି ପାରିଲା ନାହିଁ।` | — | — |
| **Saaras (`verbatim`)** | Dropped all punctuation + merged `ଆସି ପାରିଲା` → `ଆସିପାରିଲା` | 10.0% (0.0% adj) | **0.9453** |
| **Dictate (`or-IN`)** | Literally identical words; only `!` → `।` | **0.0%** (0.0% adj) | **0.6868** (**-25.9 pp**) |

**Expected:** An exact word-for-word match (`0.0% WER`, `0.0% CER`) should score `>= 0.94`, at least as high as the 10%-WER Saaras output.  
**Actual:** Prism dropped `dictate_meaning` by **25.85 percentage points** to `0.6868`, perilously close to the `0.60` review cutoff, despite `dictate_rewrote = 0.0565`.

**Workaround:** Avoid strict Prism pass thresholds (`> 0.70`) on Odia (`od-IN`) without a deterministic WER/CER fast-path (`if cer == 0.0: pass`).

**Suggested Fix:** Recalibrate `sarvam-prism` on low-resource Odia text and test punctuation/slot-order invariance across multi-question `decisions.create` calls.

---

## Reproducibility & Saved Artifacts

- **Script:** `cd backend && .venv/bin/python scripts/stress_neon_multilingual.py --phase all --save` (or `--phase reaudit --save` for 0-credit local DSP re-audit).
- **Structured JSON:** `backend/app/evidence_neon.json` (13 rows matching the `evidence_day2.json` schema plus `scores`, `acoustic`, and `cross_product` extensions).
- **WAV Clips (gitignored):** `backend/data/clips/` (13 WAV clips — all 12 new probes + reused `mix-hinglish`; compressed MP3 evidence copies ship in `frontend/public/evidence/`).
