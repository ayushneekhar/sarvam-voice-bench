# Prosody, boundaries and repeatability

26 December 2026 · 18 live synthesis attempts · 7 live recognition requests · 17 WAVs

**Start with `What?!`.** The word scored 0% WER despite an audible buzz lasting over a second. The other high-value regression case is `We won!`, which came back as `V1!` once in three runs. No spoken punctuation or tag names surfaced. All 17 WAVs contained sound and retained their endings.

## Findings

### A1 · Medium · Sustained onset on a single word

- **Input** — `What?!` · `aparna_en_companion` · `en-IN`. TTS request_id `20261226_a562d1b6-aaec-438d-a7a8-7b1612fc2734`.
- **Expected** — One short exclamation with a natural onset.
- **Observed** — A sustained “vvvv” sound leads into “What?” in a 2.08 s clip. ASR aligns the word at 1.371 s. The preceding audio measures −22.67 dBFS RMS, with no quiet 20 ms window. The other five punctuation clips align within 26 ms of the start. The timestamp estimates the extent of the stretch. A single example cannot establish whether punctuation caused it.
- **Workaround** — Review long single-word clips and try a longer phrase such as “What happened?”.
- **Suggested fix** — Check phoneme durations for extreme sustained onsets before releasing the WAV. Add single-word regressions with and without stacked marks. Text scoring alone misses this case.

### A2 · Medium · An English phrase becomes an identifier in mixed speech

- **Input** — `<shout> अरे वाह! We won! [LAUGH] <whisper> किसी को मत बताना।` · `ishita_enhi_companion` · `hi-IN`. TTS request_id `20261226_39ea47bb-c84f-4bd0-b26b-75837424dbfa`, ASR request_id `20261226_06014502-5a95-408b-aae3-67508cba1102`.
- **Expected** — `अरे वाह! We won! किसी को मत बताना।`
- **Observed** — `अरे वाह! V1! किसी को मत बताना।` in run 1, WER 25% (two edits in eight words). Runs 2 and 3 matched. The audio sounds close to “vee one”. Different WAVs went to ASR, so this establishes a round-trip ambiguity only.
- **Workaround** — Use an unambiguous phrase such as “We won the match!” and review apparent identifiers before acting on them.
- **Suggested fix** — Evaluate mixed-language decoding on near-homophones in dialogue and technical contexts. Preserve alternative readings when identifier confidence is low.

### A3 · Low · Isolated samples reach the PCM limits

Expected headroom below 0.999 absolute amplitude. These three `aparna_en_companion` WAVs hit the limits, with no consecutive hits or clearly audible breakup. This is a headroom risk. The measurements cannot establish sustained clipping.

| Exact input | Hit times in seconds | TTS request_id |
|---|---|---|
| `Wait... are you sure... really?` | 0.9475 | `20261226_5072e7f1-3b15-4115-bf01-2fb6fb2f4fae` |
| `The payment—all ₹5,000—failed.` | 4.0336 | `20261226_71122eaf-a1f8-4e7e-8fe6-a309f707ec0e` |
| [500-character passage](#500-character-passage) | 15.0577, 25.3610 | `20261226_684a5e64-ca16-4228-a41a-980ed3ada128` |

**Workaround** — Leave gain headroom when mixing. Attenuation cannot recover samples already lost. **Suggested fix** — Reserve 1 dB before PCM conversion and measure peak runs both before and after quantization.

## Punctuation and boundary checks

All English probes used `aparna_en_companion` and `en-IN`. Each row was a separate TTS request. All returned HTTP 200 except the standalone question mark.

| Exact input | WAV s | Quiet tail ms | Transcript or observation |
|---|---:|---:|---|
| `Wait... are you sure... really?` | 3.28 | 80 | “Wait, are you sure really?” Word gaps of 433 and 501 ms across the ellipses. |
| `The payment—all ₹5,000—failed.` | 4.56 | 80 | “The payment, all five thousand rupees, failed.” Word gaps of 583 and 379 ms across the dashes. |
| `What?!` | 2.08 | 220 | “What?” See A1. |
| `Seriously!!!` | 1.36 | 220 | “Seriously?” No extra words. |
| `Your train (number 12951) is delayed.` | 4.40 | 120 | “Your train number one two nine five one is delayed.” All digits present. |
| `DO NOT press cancel right now.` | 2.96 | 120 | “Do not press cancel right now.” Negation intact. 480 ms quiet after “cancel”. |
| `Ok.` | 0.56 | 120 | “Okay.” Only TTS warning in the suite, incomplete quality check. |
| `?` | — | — | HTTP 400 in 54 ms. No WAV. Expected input validation. |
| `[LAUGH]` | 1.68 | 160 | Audible laughter, peak 0.958679, empty ASR transcript. |
| `<whisper>Hi` | 1.76 | 300 | “Hi.” Audible breath before the word, which starts around 910 ms. |
| `First line.\n\n\nSecond line.\tThird.` | 3.28 | 100 | “First line. Second line. Third.” Quiet gaps of 580 and 500 ms. |
| [500-character passage](#500-character-passage) | 33.06 | 140 | All 96 words through “Silver Lake”, 0% WER. |

For `?`, TTS request_id `20261226_5346135b-e7b2-4f87-a1a5-6092eed0ec72` returned “Text must contain at least one character from the allowed languages.” This rejection has no clip or ASR row. For the amount, train number and “Okay”, literal WER penalizes valid spoken forms.

## Repeatability and speaker sweep

The A2 script ran three consecutive times on the same client with identical parameters, followed by three other catalog voices. Run 1 supplies the fourth speaker sample. Each repeat had a separate ASR request. All six WAVs had distinct PCM, zero threshold hits, zero detected tag leaks and an intact final “बताना”.

| Speaker | TTS ms | WAV s | WER | Peak | Quiet tail ms | Shout / whisper RMS dBFS |
|---|---:|---:|---:|---:|---:|---:|
| ishita_enhi_companion 1 | 921 | 4.90 | 25% | 0.9271 | 80 | −11.90 / −14.95 |
| ishita_enhi_companion 2 | 862 | 5.06 | 0% | 0.9401 | 260 | −13.19 / −14.45 |
| ishita_enhi_companion 3 | 850 | 4.90 | 0% | 0.9382 | 120 | −13.56 / −14.65 |
| ishita_enhi_customer_expressive | 925 | 6.42 | 0% | 0.9742 | 140 | −11.07 / −15.07 |
| shubh_enhi_ads | 817 | 4.18 | 0% | 0.9573 | 180 | −10.37 / −11.14 |
| simran_enhi_companion | 953 | 4.74 | 0% | 0.9502 | 160 | −10.93 / −15.02 |

- **Three repeats** — TTS min / median / max 850 / 862 / 921 ms, spread 71 ms. Duration range 160 ms, population variance 0.005689 s². WER mean 8.33%, population variance 0.013889 on the 0–1 scale. These describe three draws only.
- **Four speakers** — 4.18–6.42 s, spread 2.24 s. Shubh had the smallest level drop into the whisper (0.77 dB), Simran the largest (4.09 dB). The final line sounded softly voiced on several takes. RMS over the first two and last four timestamped Hindi words measures level contrast only. The phrases differ, so this cannot establish emotion fidelity or a speaker-specific defect.

### 500-character passage

Exactly the bench input limit, excluding the final line break.

```text
After sunrise, the station was almost empty. A porter opened the gate and waved us through. We found a window seat near the front of the train. Outside, the city slowly gave way to fields. At the first stop, a woman in a blue coat brought us tea. The children counted bridges until the rain began. By noon, we could see the sea beyond the hills. We packed our bags and checked the seats for anything we had left behind. A little dog was waiting for us on the platform. Our final stop was Silver Lake.
```

## Evidence and replay

[Day 2 format evidence](../backend/app/evidence_astra.json) maps each successful TTS request_id to `backend/data/clips/<id>.wav`. PCM is mono signed 16-bit at 22,050 Hz. Peaks use `abs(sample) / 32768`. Quiet means below −45 dBFS RMS in 20 ms windows. Tails and final words were checked together for cutoffs.

The [runner](../backend/scripts/stress_astra_prosody.py) disables retries. All seven ASR calls returned 200. One English verbatim batch covered ten short WAVs and one codemix batch covered the three additional voices. Each used approximately 250 ms spacers and word midpoints. Context can influence recognition. Batch latency is shared by its rows, so avoid summing it. The long WAV split at 19.749 s and its latencies were added. English uses the verbatim result in both transcript fields. Codemix rows have a null verbatim field.

From `backend/`, replay the local WAVs and scrubbed `data/astra/` checkpoints with `.venv/bin/python scripts/stress_astra_prosody.py`. Both directories are gitignored. On a fresh checkout, `--live` authorizes up to 25 requests and `--export` writes the evidence file. Existing checkpoints are reused. Keep both directories together when copying the run.
