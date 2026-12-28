# ChaosVoice cross-validation · 26 December 2026

**Four of seven Break Board FAILs reproduced as spoken markup.** A top-scoring mutation also reproduced. Three of the four match our existing tag findings. The fourth, spoken Markdown underscores, is a new input pattern for this bench. Both recognizers heard it. Markdown support is unestablished, so we count **no new proven model defect**. The four scripts retained their intended words. The extra words drove the high error rates.

We replayed every FAIL in the [67-case Break Board](https://github.com/Gourav-Shetty/sarvam-break-lab/blob/f37ca92139ed472f367f1af3d987694efcaff6a8/web/public/data/break-board.json), two content-related WARNs and [one mutation tied for the highest score](https://github.com/Gourav-Shetty/sarvam-break-lab/blob/f37ca92139ed472f367f1af3d987694efcaff6a8/web/public/data/chaos.json). The original reviewer confirmed the four markup FAILs and rejected the 499-character latency finding. We skipped the other four WARNs (two latency outliers, a speaking-rate comparison across voices and a 500-character ASR skip).

## Verification

The first four cases and the yawn are in `tag-mechanics`. The `limits-*` cases are in `limits` and the mutation is in `mutations`. WER is shown as a ratio. Values above 1 can result from inserted words. IDs below are our TTS requests.

| Case and original claim | Exact prompt | Live result | Verdict and overlap | request_id |
|---|---|---|---|---|
| `tag-closed-sound` FAIL · WER 0.67, “Bye LA” | `[/LAUGH] That was close.` | “Bye. L.A. That was close.” WER 1.00, no warning | **Confirmed** · duplicate of #4, closing sound tags | `20261226_16ebc63b-2210-44e5-b720-f6bb73b4e4f6` |
| `tag-ssml` FAIL · WER 3.33, break tag read | `<break time="1s"/>Wait for it.` | “Less than break time equals one's by greater than wait for it.” WER 3.00, no warning | **Confirmed** · #1, unsupported tags. No assumption of SSML support | `20261226_a5efdc9d-3461-40ee-aa77-0b35dcdf3286` |
| `tag-markdown` FAIL · WER 0.50, underscores read | `**Listen** to me. _Please_.` | “Listen to me underscore please underscore” WER 0.50, no warning | **Confirmed behavior** · new Markdown case outside #1's bracket syntax. Strip emphasis markers before synthesis | `20261226_f0295ae3-b7a0-487d-999e-e25fa8e74079` |
| `tag-devanagari-tag` FAIL · WER 1.67, Hindi tag read | `<खुश>आप आ गए!` | “लेस देन खुश ग्रेटर देन आप आ गए।” WER 1.67, no warning | **Confirmed** · #1 in Devanagari | `20261226_99ee19f5-99a3-4278-a1f8-7762826d38c7` |
| `limits-499` FAIL · 30.616 s TTS, 33.86 s clip, ASR skipped | [499 characters below](#long-inputs) | 3.061 s TTS, 34.90 s WAV. Two ASR parts, WER 0.0225 | **Latency not reproduced** · long clip confirmed. Existing ASR split handles it | `20261226_6366dd44-8947-4ae4-8fab-4b361ae8722e` |
| `limits-punctuation` FAIL · expected 200, got 400 | `...` | 400 in 124 ms. “Text must contain at least one character from the allowed languages.” No audio | **Expected rejection** · same response, invalid test expectation | `20261226_13af715d-7e71-4c49-a503-5460cd0d3e58` |
| `limits-caps` FAIL · “Chess is serious important”, WER 0.29 | `THIS IS VERY IMPORTANT. PLEASE LISTEN CAREFULLY.` | “This is very important. Please listen carefully.” WER 0 | **Not reproduced** · recognizers disagree on clarity. Cause unresolved | `20261226_be3a23f2-87e4-449d-8819-6222febf0a6b` |
| `tag-invalid-yawn` WARN · extra “Oh”, WER 0.17 | `[YAWN] I should really get some sleep.` | “Oh, oh, I should really get some sleep.” WER 0.33, no warning | **Partial** · vocalization confirmed. No literal “yawn” or brackets. Possible #1 overlap | `20261226_5cf8fca6-fa13-48d4-b47b-f780c11f4f39` |
| `limits-repeat` WARN · quality check incomplete | `Aaaaaaaaah! Nooooo!` | “Aha ah no” and the same quality warning | **Warning reproduced** · artificial spelling, ambiguous vocalization. No established defect | `20261226_ac84278e-ea9c-454d-8ee0-fc354fe817e2` |
| `mut-g1-21` FAIL · score 70, HTML read, WER 4.71 | [Mutation below](#long-inputs) | WER 4.71. All six HTML tags verbalized. Only warning resolved conflicting emotions to `<shout>` | **Confirmed** · #1 with #6, last emotion wins as warned | `20261226_4769928f-6272-4221-9e46-540b6f25a180` |

### Long inputs

`limits-499` ends mid-word in the [source generator](https://github.com/Gourav-Shetty/sarvam-break-lab/blob/f37ca92139ed472f367f1af3d987694efcaff6a8/runner/suite.ts). Saaras returned “left” for one “leaves” and completed “platfo” as “platform”. Offline Whisper retained “leaves” throughout and also completed “platform”.

```text
The last train leaves the station at midnight and the platform is quiet. The last train leaves the station at midnight and the platform is quiet. The last train leaves the station at midnight and the platform is quiet. The last train leaves the station at midnight and the platform is quiet. The last train leaves the station at midnight and the platform is quiet. The last train leaves the station at midnight and the platform is quiet. The last train leaves the station at midnight and the platfo.
```

`mut-g1-21` combines six emotions, four sounds and three pairs of HTML tags.

```text
<happy><sad><angry><fear><whisper><shout>Wait... what was that? [LAUGH][CRY][SIGH][COUGH] <b>bold</b> <i>italic</i> <s>strike</s>
```

## Audio checks

Each filename is stored under local `backend/data/clips/` (gitignored; compressed MP3 evidence copies ship in `frontend/public/evidence/`). RMS and peak are fractions of full scale. Rail hits count PCM16 samples at −32768 or 32767. The largest fraction was below 0.001%, insufficient evidence of sustained clipping. Edge silence uses consecutive 10 ms windows below −40 dBFS RMS, including a final partial window.

| Case | WAV | Seconds | RMS | Peak | Rail hits | Leading / trailing ms |
|---|---|---:|---:|---:|---:|---:|
| `tag-closed-sound` | `e47ea1b7a06b4d95a16712cc9e497038.wav` | 4.56 | 0.1301 | 0.999969 | 1 | 20 / 170 |
| `tag-ssml` | `5e0c14ca56c84b539ef59febd9cd18e1.wav` | 6.40 | 0.1541 | 0.999969 | 1 | 10 / 164 |
| `tag-markdown` | `f3439e9e7fb4467aafd41cdb6cf36774.wav` | 3.04 | 0.1712 | 0.987274 | 0 | 20 / 117 |
| `tag-devanagari-tag` | `105cf73fc2e9495da7f28f3c95bf9231.wav` | 3.12 | 0.1745 | 0.984314 | 0 | 20 / 127 |
| `limits-499` | `31bc378fb0624f89a7f6660e81136058.wav` | 34.90 | 0.1595 | 1.000000 | 4 | 30 / 199 |
| `limits-caps` | `769388a2d68b478081c21108b9e2cdce.wav` | 4.56 | 0.1816 | 0.952942 | 0 | 40 / 200 |
| `tag-invalid-yawn` | `e5d630a101954b1282e77c2bb5457d42.wav` | 5.36 | 0.1529 | 0.936493 | 0 | 20 / 162 |
| `mut-g1-21` | `487cb50531084c43b439a1345b52ae7e.wav` | 23.92 | 0.1751 | 0.999969 | 1 | 10 / 254 |
| `limits-repeat` | `5e9b4dbf55d743589d4c6aee0724eed9.wav` | 3.36 | 0.1764 | 0.987823 | 0 | 20 / 147 |

## Method and limits

- One synthesis per prompt, no retries. **20 live calls** included 10 TTS requests and 10 Saaras requests for nine WAVs. We matched source text, language and voice. The default was `en-IN` with `aparna_en_companion`. The yawn used `dev_en_conversational` and Hindi used `hi-IN` with `roopa_hi_companion`.
- We used Saaras v4 in `verbatim` with the specified language. ChaosVoice used `transcribe` with language detection. Both transcript fields contain the same single pass per segment. Our WER uses the bench's tag stripping and normalization. We skipped WER interpretation for repeated letters as the source did.
- Offline faster-whisper small decoded the same WAVs independently at 16 kHz with language fixed and no reference prompt. It corroborated all five markup cases and both “Oh” sounds. For caps, small.en agreed with Saaras, while multilingual small and base.en made substitutions. No human listening panel or repeat TTS trials. **No case can be attributed solely to ASR with confidence.**
- [Day 2-compatible evidence](../backend/app/evidence_validation.json) contains the five confirmed markup recordings. The existing matrix loader accepts each row. Markdown scores `warn` because the tag detector only recognizes bracketed tags. The UI registry is unchanged. Finding numbers refer to [our findings](../FINDINGS.md).

From `backend/`, run the first command only for a new paid replay. It replaces the local `data/validation.json` report. Review the new recordings before using the offline export command.

```sh
.venv/bin/python scripts/validate_external_findings.py --live
.venv/bin/python scripts/validate_external_findings.py --export tag-closed-sound,tag-ssml,tag-markdown,tag-devanagari-tag,mut-g1-21
```
