<div align="center">

<img src="docs/logo.svg" width="96" height="96" alt="Sarvam Voice Lab logo">

# Sarvam Voice Lab

**Hear the bug. See why WER missed it. Stop it before it ships.**

[**Open live app →**](https://bulbul.neekhar.dev) · [Can Your Ear Beat WER?](https://bulbul.neekhar.dev/#/ear-test) · [Watch 60s film](https://bulbul.neekhar.dev/demo-v3.mp4) · [Checkpoint 3 Stranger Test](https://bulbul.neekhar.dev/checkpoint3.mp4) · [1-Page Engineering Report](docs/TTS_ENGINEERING_REPORT.md) · [18 Verified Bugs](#18-verified-bugs) · [Architecture](#architecture)

[![CI](https://github.com/ayushneekhar/sarvam-voice-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/ayushneekhar/sarvam-voice-bench/actions/workflows/ci.yml)
[![11 Sarvam products](https://img.shields.io/badge/Sarvam_products-11-34d399?style=flat-square&labelColor=0b0f0e)](#how-sarvam-is-used)
[![18 verified bugs](https://img.shields.io/badge/verified_bugs-18-ff5a5f?style=flat-square&labelColor=0b0f0e)](FINDINGS.md)
[![382 backend & 52 frontend tests](https://img.shields.io/badge/tests-382_backend_%26_52_frontend-34d399?style=flat-square&labelColor=0b0f0e)](backend/tests)
[![Preflight Shield under 0.12 ms](https://img.shields.io/badge/Preflight_Shield-%3C0.12_ms-34d399?style=flat-square&labelColor=0b0f0e)](#shield-and-postflight)
[![Beta Testers Track](https://img.shields.io/badge/track-Beta_Testers-ffac4a?style=flat-square&labelColor=0b0f0e)](FINDINGS.md)
[![Live](https://img.shields.io/badge/live-bulbul.neekhar.dev-34d399?style=flat-square&labelColor=0b0f0e)](https://bulbul.neekhar.dev)

<a href="https://bulbul.neekhar.dev"><img src="docs/screenshots/verdict-home.png" alt="Findings home: QuickShield live text preview, four playable bug cards led by Bug 13's 1.37s buzz at 0% WER, v3 vs Latest and streaming benchmark, and 18 verified findings"></a>

</div>

**The transcript says 0% error. Your caller hears 1.37 seconds of buzz — or writes down the wrong order code — or gets a payment deadline shifted by 11 months.** Sarvam Voice Lab synthesizes scripts with **Bulbul**, transcribes them with **Saaras**, inspects the raw PCM waveform itself (**Postflight DSP**), and cross-checks meaning across **Dictate**, **Prism**, and **Token Factory**. It uncovered **18 bugs** across 11 Indian languages and ships a **`<0.12 ms` Preflight Shield**, a drop-in OpenAI-compatible **`/v1/audio/speech`** proxy, and a CI **`voice_gate.py`** release gate.

## Why Sarvam Voice Lab (Beta Testers Track)

1. **Pushes Sarvam's latest TTS model to the limit:** 18 verified bugs across 5 products in the 76-clip probe matrix (plus Voice Agents turns), a **320-trial 50× repeat study** against public `bulbul:v3` & `bulbul:v4-flash` with 95% Wilson intervals, and a **3-transport streaming TTFB benchmark** (`2,128 ms → 207 ms`, `−87.8%` wait on HTTP streaming vs. WebSocket Error 400).
2. **Wild test harness + shippable defense:** Zero-login live 11-product workbench at [bulbul.neekhar.dev](https://bulbul.neekhar.dev), blind **["Can Your Ear Beat WER?"](https://bulbul.neekhar.dev/#/ear-test)** listening challenge, parity-tested Python/TypeScript Preflight Shield, Postflight DSP fault detector, drop-in `/v1/audio/speech` proxy, and a power-cut-proof static mirror builder.
3. **Actionable engineering feedback for Team Sarvam:** Prioritized P0/P1/P2 fixes with exact `request_id`s in the **[1-Page TTS Engineering Report](docs/TTS_ENGINEERING_REPORT.md)**, an MCP connector for **Sarvam Cowork**, and strict zero-NDA-leak CI enforcement.

## Try it in 60 seconds

No sign-up, no key, no credits. Everything below replays saved recordings and runs locally in your browser.

1. **Test your ear against WER (30s).** Open [**"Can Your Ear Beat WER?"**](https://bulbul.neekhar.dev/#/ear-test) and judge five real clips blind before the WER score is revealed.
2. **Hear a bug that WER scores as perfect.** Open [bug #13](https://bulbul.neekhar.dev/#/bug/13) (or press play right on the home page). The red region is 1.37 s of buzz before "What?!", at 0% WER (`1/50` tail event in the repeat study).
3. **Watch three products miss one date — and hear all three repeat-study arms.** Open [bug #12](https://bulbul.neekhar.dev/#/bug/12). `૨૦૨૬` fails **50/50** times, ASCII `2026` still fails **20/20** times (Dictate turns it into `2-02-26`, Prism passes at 94%), and writing `બે હજાર છવ્વીસ` fixes it **0/20** times.
4. **Compare `bulbul:v3` vs. Latest TTS & Streaming live.** Scroll to the **v3 vs Latest TTS & Streaming Benchmark** panel on the home page to A/B listen across 9 scripts and inspect the `2,128 ms → 207 ms` (`−87.8%`) streaming TTFB bars and WebSocket 400 finding.
5. **Set off the Shield.** Paste a line right at the top of the home page, or open [Studio](https://bulbul.neekhar.dev/#/studio), choose **Markdown** next to *Try a trap*, and click **Hear before / after** (`92.9% → 0.0%` WER).
6. **Watch the [60-second film](https://bulbul.neekhar.dev/demo-v3.mp4)** or the **[Checkpoint 3 Stranger Test](https://bulbul.neekhar.dev/checkpoint3.mp4)**, read the **[1-Page TTS Engineering Report](docs/TTS_ENGINEERING_REPORT.md)**, or open [Products](https://bulbul.neekhar.dev/#/products) to inspect all 11 Sarvam integrations.

## Evidence & Engineering Docs

| Document | Audience | What's inside |
| --- | --- | --- |
| [**1-Page TTS Engineering Report**](docs/TTS_ENGINEERING_REPORT.md) | Sarvam TTS engineers | Prioritized P0/P1/P2 fixes, 50× repeat rates with 95% Wilson CIs vs. `v3` & `v4-flash`, Bug #12 three-arm proof, streaming TTFB |
| [**FINDINGS.md**](FINDINGS.md) | Full technical dossier | All 18 bugs with exact scripts, transcripts, request IDs, workarounds, reproduction snippets, and DX notes |
| [**Baseline vs. Latest & Streaming**](docs/BASELINE_VS_LATEST.md) | Latency & regression audit | 9 head-to-head `bulbul:v3` vs. Latest TTS pairs, PCM16 DSP metrics, HTTP Stream (`213 ms` TTFB) vs. WS Error 400 |
| [**Prosody & Boundaries Suite**](docs/STRESS_ASTRA.md) | Acoustic edge cases | Punctuation onset (`What?!`), repeatability (`We won!` → `V1!`), speaker level contrast, 500-char boundary |
| [**Multilingual & Cross-Product Suite**](docs/STRESS_NEON.md) | Indic & pipeline QA | 8 non-Devanagari scripts × 5 tags (`0/40` leaks), native numerals, Saaras vs. Dictate vs. Prism disagreements, dead-air DSP |
| [**External Cross-Validation**](docs/VALIDATION_EXTERNAL.md) | Reproducibility check | Independent replay of another tester's Break Board FAILs, confirming 4 markup leaks and isolating test-harness artifacts |

## See it

**The waveform shows what the transcript hides.** The transcript is right, so WER is 0%. The audio check marks the buzz at 0–1.37 s.

[![Bug 13: a waveform with the first 1.37 seconds shaded red, above matching expected and heard text](docs/screenshots/annotated-waveform.png)](https://bulbul.neekhar.dev/#/bug/13)

**The Shield fixes the script, and Postflight checks the sound.** Four failing scripts went to 0% WER. In the Markdown clip, Postflight still flags a 648 ms gap that WER cannot see.

[![Studio: Preflight with 4 fixes, and before and after recordings at 92.9% and 0% WER with Postflight results](docs/screenshots/shield-proof.png)](https://bulbul.neekhar.dev/#/studio)

**One wrong year passes through three products.** The disagreement chain shows where it broke, and that the last check let it through.

[![Bug 12: Script, Bulbul, Dictate and Prism in a row, with the output of each](docs/screenshots/disagreement-chain.png)](https://bulbul.neekhar.dev/#/bug/12)

<details>
<summary><b>On a phone</b></summary>
<br>
<img src="docs/screenshots/mobile-home.png" width="300" alt="The findings home on a 390 pixel wide phone">
</details>

## How Sarvam is used

**11 Sarvam products, each with a job in the app.** Every call to Sarvam is in [`backend/app/sarvam.py`](backend/app/sarvam.py), in the function named here. One `SARVAM_API_KEY` covers products 1 to 10 (including the live `sarvam-105b-conversations` Voice Agents pipeline), while optional hosted Samvaad credentials enable the hosted Voice Agents engine and **Cowork** agents connect inbound over HTTPS via the live remote MCP server (`POST /api/cowork/mcp`) and `cowork/SKILL.md`.

| # | Product | What it does here | Try it | Endpoint | Code |
| --- | --- | --- | --- | --- | --- |
| 1 | **Bulbul** (text to speech) | Performs the tagged script in the chosen voice | Studio → *Synthesize* | `POST /api/synthesize` | `synthesize()` |
| 2 | **Saaras** (speech to text) | Transcribes the clip, so it can be scored against the script | Studio → *Run WER Stress Test* | `POST /api/stress-test` | `transcribe()` |
| 3 | **Mayura / Sarvam Translate** | Translates a script between the 11 languages and keeps every tag in place. Sarvam's language identification finds the source language | Studio → *Translate Script* | `POST /api/translate` | `translate()` |
| 4 | **Sarvam 105B** | *AI Script Director* writes or improves a tagged script. *Diagnose* explains why a run drifted or leaked tags and suggests a rewrite | Studio → *AI Script Director*, or open a run → *Diagnose* | `POST /api/direct-script`, `POST /api/analyze-run/{id}` | `chat()`, prompts in `director.py` |
| 5 | **Dictate** | Turns a voice recording into clean, punctuated script text. The bench can compare it with Saaras on the same clip | Studio → *Voice Dictate*, or open a run → *Compare with Dictate* | `POST /api/dictate` | `dictate()` |
| 6 | **Document AI** | Reads the text of a PDF or image into the editor, split into parts that fit | Studio → *Import PDF / Image* | `POST /api/extract-document` | `extract_document()` |
| 7 | **Sarvam Prism** (Decisions API, `sarvam-prism`) | *Quality Gate* gives the probability that a script sounds natural, that its tags fit, and that each emotion tag suits its words, in one forward pass. It also judges whether a translation or a transcript kept the meaning | Studio → *Quality Gate*, or open a run → *Check meaning* | `POST /api/prism/evaluate` | `decide()`, questions in `quality.py` |
| 8 | **Token Factory** (`/v2/embeddings` and `/v2/chat/completions`) | *Embeddings* (`embeddinggemma-2`): semantic similarity of script and transcript, or of source and translation, shown beside WER. *Second opinion*: an open-weight model (`gemma4`, `qwen38-27b` or `deepseekv4.1-flash-1214`) and Sarvam 105B judge the same run separately | Open a run → *Second opinion (Token Factory)* or *Check meaning*, or *Quality Gate* after a translation | `POST /api/semantic-similarity`, `POST /api/token-factory/compare` | `embed()`, `token_factory_judge()` |
| 9 | **Content Studio** (Dubbing API) | Dubs a Studio clip or an uploaded audio or video clip into another language in the same voice, shows live progress, and plays both side by side | Studio → *Dub clip* | `POST /api/dub`, `GET /api/dub/{id}` | `start_dub()`, `dub_progress()`, jobs in `dubbing.py` |
| 10 | **Voice Agents** (Samvaad) | *Expressive Voice Agent Stress Tester*: a persona answers in tagged speech, and every line is transcribed again and checked for WER, tag leaks and latency. See [how it works](#voice-agents) for what is live and what needs a key | [*Voice Agent*](https://bulbul.neekhar.dev/#/voice-agent) tab | `GET /api/voice-agent/personas`, `POST /api/voice-agent/turn` | `agent_reply()`, `hosted_agent_reply()`, personas in `voice_agent.py` |
| 11 | **Cowork** | *Cowork Connector*: a Cowork agent runs the voice QA audit every day, checks for tag leaks and drafts bug reports. See [how to connect it](#cowork) | [Products](https://bulbul.neekhar.dev/#/products) → *Connect Cowork* | `POST /api/cowork/mcp`, `POST /api/cowork/audit` | [`cowork.py`](backend/app/cowork.py), [`cowork/SKILL.md`](cowork/SKILL.md), [`cowork/openapi.json`](cowork/openapi.json) |

### Voice Agents

Each turn runs the loop of a call: write a reply, say it, then hear it again as a test.

```text
message + history ──► reply (LLM) ──► unsupported tags removed ──► Bulbul ──► Saaras ──► WER, leaks, latencies
```

The reply comes from one of two engines:

| `engine` | What writes the reply | Status |
| --- | --- | --- |
| `pipeline` (default) | This app, using `sarvam-105b-conversations` (the dialogue model [Sarvam documents for Voice Agents](https://docs.sarvam.ai/voice-agents/build/models.md)) chained with Bulbul and Saaras | **Live** on `bulbul.neekhar.dev` |
| `hosted` (optional) | An agent on Sarvam's hosted Samvaad platform over the official `sarvam-conv-ai-sdk` WebSocket text channel | **Wired & SDK-tested** (activate by setting the four `SARVAM_VOICE_AGENT_*` vars in `.env.local`) |

The platform refuses the model API key ("Invalid API key format"). To connect an agent:

1. Create an agent at [indus.sarvam.ai/samvaad](https://indus.sarvam.ai/samvaad), paste a persona's `instructions` from `GET /api/voice-agent/personas`, and commit a version.
2. Create a key under Voice Agents → Settings → API Key.
3. Set the four `SARVAM_VOICE_AGENT_*` values from [`.env.example`](.env.example).

With `hosted`, only the reply comes from the platform. Bulbul and Saaras still run in this app, so the scores stay comparable.

| Persona | Stresses | Default language |
| --- | --- | --- |
| `support-agent` | Amounts, dates, UPI, IST | English |
| `storyteller` | A new emotion in every sentence, sounds in a row | Hindi |
| `hinglish-coach` | Switching languages inside a sentence | Hindi |

```bash
curl -s localhost:8787/api/voice-agent/turn -H 'Content-Type: application/json' -d '{
  "persona_id": "support-agent", "language": "en-IN",
  "message": "My UPI payment of ₹12,450 failed.", "history": []
}'
```

The answer has `reply_script`, `audio_url`, `transcript`, `wer`, `adjusted_wer`, `cer`, `tag_leaks`, `dropped_tags`, `warnings`, `latencies_ms` (`llm`, `tts`, `asr`, `caller_wait`, `total`) and `request_ids` (`llm`, `tts`, `asr`). For the next turn, append `{"role": "user", "content": message}` and `{"role": "assistant", "content": reply_script}` to `history`. The server keeps no conversation, but each reply is saved as a public run under `run_id`, so it can be diagnosed like any other.

### Cowork

[Sarvam Cowork](https://indus.sarvam.ai/indus) agents work with connectors, skills, knowledge bases and scheduled tasks. This app supplies one of each:

| In Cowork | Add this | What it gives the agent |
| --- | --- | --- |
| Connectors → custom connector, no sign-in | `https://bulbul.neekhar.dev/api/cowork/mcp` | Two free tools: `run_voice_qa_audit` and `read_findings` |
| Skills → upload | [`cowork/SKILL.md`](cowork/SKILL.md) | How to read the audit, compare it with the last one and draft a bug report |
| Knowledge Bases → upload | [`FINDINGS.md`](FINDINGS.md) | The evidence behind every bug |
| Scheduled Tasks | `scheduled_audit` in [the manifest](https://bulbul.neekhar.dev/api/cowork/manifest) | A daily audit at 09:00 IST |

The connector URL is a remote MCP server, because that is what [Sarvam's connectors](https://docs.sarvam.ai/managed-agents/features/mcp-connectors.md) accept. For an agent that calls HTTP APIs instead, [`cowork/openapi.json`](cowork/openapi.json) describes the same audit in OpenAPI 3.1.

**Verification:** the remote MCP endpoint (`https://bulbul.neekhar.dev/api/cowork/mcp`) is live over HTTPS and verified end-to-end with the official MCP Python client (`run_voice_qa_audit` and `read_findings`), alongside a validated OpenAPI 3.1 spec (`cowork/openapi.json`) and ready-to-upload `cowork/SKILL.md`.

```bash
curl -s -X POST https://bulbul.neekhar.dev/api/cowork/audit
```

The audit reads saved evidence and makes no paid call. `{"live": true, "probe_id": "closing-laugh-en"}` also speaks one regression probe again. That uses credits, counts towards the rate limits, and is not offered through the connector, so a scheduled agent that uses only the connector cannot spend anything. Visitors' scripts never appear in the audit, only counts and run IDs.

After changing the Cowork endpoints, run `cd backend && .venv/bin/python scripts/export_openapi.py`. A test fails if the file is out of date.

### Token Factory second opinion

Open a run, pick a model and choose **Second opinion (Token Factory)**. The result shows both verdicts with an *Agree* or *Disagree* pill. The API is `POST /api/token-factory/compare` with `{"run_id", "model"}`.

Both judges get the same evidence and the same JSON schema through `/v2/chat/completions`, and neither sees the other's answer. They agree when they name the same category. In our four live checks they agreed once. Sarvam 105B, which skips its reasoning when given a schema, called a number format a tag leak, and found no problem in the clip with four spoken tags that `gemma4` judged correctly. Treat a disagreement as a reason to listen to the clip.

### Reading the meaning checks

WER counts words, so it punishes a Hinglish word written in the other script as hard as a wrong one. The meaning checks separate the two:

| Pair | WER | Prism, meaning kept | Token Factory similarity |
| --- | --- | --- | --- |
| A saved Hinglish run, scored down for its script | 45.5% | 93% | 0.981 |
| The saved tag-leak run | 87.5% | 11% | 0.942 |
| "The meeting is at five tomorrow." and "… at nine tomorrow." | 16.7% | 3% | 0.948 |

- **Trust Prism for facts.** Embeddings put five and nine o'clock close together, and unrelated sentences still score about 0.70. Similarity shows whether two texts are about the same thing, not whether they agree.
- **Pills.** Green is 60% or more, amber 40 to 60%, red below 40%. Prism's probabilities vary slightly between identical requests.
- **Sound tags** such as `[LAUGH]` count in *Tags fit* but get no pill of their own. When asked about a single sound, Prism did not tell a fitting laugh from one at a funeral.

## 18 Verified Bugs

5 high, 11 medium and 2 low. Each one has a saved clip, the request IDs, a workaround and a suggested fix, in the app, in **[FINDINGS.md](FINDINGS.md)**, and condensed for engineers in the **[1-Page TTS Engineering Report](docs/TTS_ENGINEERING_REPORT.md)**. Several rest on a single clip, and FINDINGS.md notes which (alongside our 50× repeat study).

| # | Severity | Bug | Product | Our cover |
| --- | --- | --- | --- | --- |
| [1](https://bulbul.neekhar.dev/#/bug/1) | 🔴 High | Unsupported tags are spoken without a warning | Bulbul | Fixes |
| [4](https://bulbul.neekhar.dev/#/bug/4) | 🔴 High | Closing sound tags are spoken without a warning | Bulbul | Fixes |
| [7](https://bulbul.neekhar.dev/#/bug/7) | 🔴 High | Letters in order codes and UPI IDs are swapped or added | Bulbul | Warns |
| [8](https://bulbul.neekhar.dev/#/bug/8) | 🔴 High | Markdown headings, HTML tags and empty brackets are spoken | Bulbul | Fixes |
| [12](https://bulbul.neekhar.dev/#/bug/12) | 🔴 High | The year ૨૦૨૬ becomes the date 2-02-26, and the quality check passes it | Bulbul, Dictate, Prism | Warns (digit conversion alone still fails 20/20; Gujarati words fix it 20/20) |
| [2](https://bulbul.neekhar.dev/#/bug/2) | 🟠 Medium | Romanized Hinglish does not match Saaras' Devanagari | Saaras | Warns |
| [5](https://bulbul.neekhar.dev/#/bug/5) | 🟠 Medium | Saaras writes Hindi numbers as digits but often leaves English ones as words | Saaras | Upstream |
| [9](https://bulbul.neekhar.dev/#/bug/9) | 🟠 Medium | Numbers are read in the language of the code, not of the sentence | Bulbul | Warns |
| [10](https://bulbul.neekhar.dev/#/bug/10) | 🟠 Medium | Verbatim mode writes Hindi numbers as English ones | Saaras | Upstream |
| [11](https://bulbul.neekhar.dev/#/bug/11) | 🟠 Medium | Mayura deletes the voice's tags | Mayura | Upstream |
| [13](https://bulbul.neekhar.dev/#/bug/13) | 🟠 Medium | “What?!” starts with over a second of buzz | Bulbul | Postflight |
| [14](https://bulbul.neekhar.dev/#/bug/14) | 🟠 Medium | “We won!” came back as “V1!” in one of three identical runs | Bulbul, Saaras | Upstream |
| [15](https://bulbul.neekhar.dev/#/bug/15) | 🟠 Medium | Dictate writes every English word of a Hinglish sentence in Devanagari | Dictate, Prism | Upstream |
| [16](https://bulbul.neekhar.dev/#/bug/16) | 🟠 Medium | Dictate writes rupees as ₹ in Tamil but as a word in Gujarati | Dictate | Upstream |
| [17](https://bulbul.neekhar.dev/#/bug/17) | 🟠 Medium | Long digital silence inside a sentence, and peaks at full scale | Bulbul | Postflight |
| [18](https://bulbul.neekhar.dev/#/bug/18) | 🟠 Medium | Prism scores an exact Odia match far below one with an error | Prism | Upstream |
| [3](https://bulbul.neekhar.dev/#/bug/3) | 🔵 Low | Punjabi spelling variants count as word errors | Saaras | Upstream |
| [6](https://bulbul.neekhar.dev/#/bug/6) | 🔵 Low | Of two emotion tags in a row, only the last one counts | Bulbul | Warns |

*Our cover*: **Fixes** and **Warns** are the Shield, before synthesis. **Postflight** checks the audio afterwards. **Upstream** needs a change at Sarvam or in the workflow.

**What works well:** the 11-language baseline averaged 3.3% WER with no tag read out, and 6 languages scored 0%. Mixed-script Hinglish, Tanglish and Benglish scored 0% adjusted WER.

In the [repeat study](backend/app/evidence_repeats.json), Latest TTS spoke the unsupported tag (#1) **50/50** times and misspelled the order code (#7) **34/50** times, compared with **1/10** on v3 and **1/10** on v4-flash. The Gujarati year (#12) failed **50/50** times as `૨૦૨૬`, **20/20** as ASCII `2026` and **0/20** as Gujarati words. The rare “What?!” buzz (#13) recurred **1/50** times at **0% WER**. Each rate applies to one script and voice per model.

### `bulbul:v3` vs. Sarvam's latest TTS model

Nine scripts, the same text for both models, one take each:

| | `bulbul:v3` | Latest TTS | |
| --- | --- | --- | --- |
| Average adjusted WER | 61.3% | **28.4%** | −32.9 points |
| Tags read out loud | 15 | **4** | |
| Average REST latency | 2,312 ms | **1,794 ms** | −22.4% |
| Onset of "What?!" | **25 ms** | 1,371 ms of buzz | Regression |
| Clips that touch full scale | **0 of 9** | 3 of 9 | Regression |

**Streaming cuts the wait for speech by 87.8%.** Over three voice agent turns, the first playable audio of the latest model arrived after **213 ms** from `POST /text-to-speech/stream`, against 1,744 ms for REST. With the language model's time added, the caller waits 0.54 s instead of 2.07 s. The WebSocket endpoint rejects the latest model with error 400, while `bulbul:v3` answers there in 33 ms on an open connection. This is a benchmark: the app itself still uses REST.

Every script, request ID and recommendation is in **[docs/BASELINE_VS_LATEST.md](docs/BASELINE_VS_LATEST.md)** and summarized in the **[1-Page TTS Engineering Report](docs/TTS_ENGINEERING_REPORT.md)**.

## Shield and Postflight

**Shield** cleans a script before synthesis. It removes Markdown, HTML, closing sound tags and tags that the voice does not know, converts native decimal digits in nine Indic scripts to ASCII (૨૦૨૬ → 2026), and warns about converted digits, Gujarati years, codes, UPI IDs, stacked emotions and language mismatches. It is a set of regular expressions and lists every edit in `shield_result`. It is on for `/api/synthesize`, `/api/stress-test` and `/api/voice-agent/turn`. **Send `"shield": false` to hear what the markup does.** The frontend has the same rules, and both are tested against [`shared/shield_cases.json`](shared/shield_cases.json).

```bash
curl -s localhost:8787/api/shield/preview -H 'Content-Type: application/json' \
  -d '{"text": "## Hi <b>there</b> [/LAUGH]"}'   # free, calls nothing
```

**Postflight** checks the audio of every new clip for faults that WER cannot see: silence of over 600 ms inside the script, a buzz before the first word, clipping, and loudness. The report is in `postflight`, with regions to mark on the waveform.

**Speed.** Under 0.12 ms on each of the four scripts below (99th percentile of 2,000 runs on our server, median 0.02 to 0.05 ms). A 500-character script full of Markdown takes about 0.24 ms.

Four failing scripts, synthesized again after the Shield (one take each, `GET /api/shield/examples`):

| Script | WER before | WER after |
| --- | --- | --- |
| Markdown and HTML | 92.9% | 0.0% |
| Closing `[/LAUGH]` | 25.0% | 0.0% |
| Four unsupported tags | 87.5% | 0.0% |
| `<break time="1s"/>` | 300.0% | 0.0%, but without the pause |

### Drop-in OpenAI-compatible shielded proxy (`POST /v1/audio/speech`)

Point any existing OpenAI TTS client or `curl` call at `/v1/audio/speech` to get automatic Preflight Shield cleaning (Markdown, HTML, closing/unsupported tags, and 9-script native Indic numerals like `૨૦૨૬ → 2026`) in front of Sarvam TTS with zero SDK changes:

```bash
curl -sS https://bulbul.neekhar.dev/v1/audio/speech \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "bulbul:v3",
    "voice": "aparna_en_companion",
    "input": "## Your appointment: bring <b>original</b> documents. [/LAUGH]",
    "response_format": "wav"
  }' \
  --output shielded-speech.wav
```

For local use, replace `https://bulbul.neekhar.dev` with `http://localhost:8787` (or set `base_url="http://localhost:8787/v1"` in the OpenAI Python/Node SDK).

### One-command release-gate CLI (`voice_gate.py`)

Run Preflight Shield and Postflight audio QA checks in CI or before a release with one command — exits non-zero when scripts leak markup/tags or clips fail audio quality gates:

```bash
python backend/scripts/voice_gate.py
```

## Architecture

```mermaid
flowchart TD
    subgraph CLIENTS["Clients"]
        UI["React 19 UI"]
        CW["Sarvam Cowork agent (MCP client)"]
    end

    subgraph API["FastAPI"]
        REST["REST API: /api/*"]
        MCP["MCP server: /api/cowork/mcp"]
    end

    subgraph WRITE["Sarvam: write the script"]
        LLM["Sarvam 105B"]
        MAYURA["Mayura"]
        DICTATE["Dictate"]
        DOC["Document AI"]
        AGENT["Voice Agents"]
    end

    SHIELD["Preflight Shield: removes markup in under 0.12 ms"]

    TTS["Bulbul: text to speech"]
    DUB["Content Studio: dubbing"]

    subgraph CHECK["Listen and judge"]
        DSP["Postflight DSP: silence, buzz, clipping"]
        ASR["Saaras and Dictate: transcripts, WER, tag leaks"]
        JUDGE["Prism and Token Factory: meaning, second opinion"]
    end

    DB[("SQLite runs + WAV clips")]
    BUGS[("Saved evidence: 18 bugs")]
    OUT["Live verdict + annotated waveforms"]

    UI --> REST
    CW --> MCP
    REST --> WRITE
    WRITE -->|"tagged script"| SHIELD
    SHIELD -->|"clean script"| TTS
    TTS -.->|"optional"| DUB
    TTS -->|"audio"| CHECK
    CHECK -->|"runs"| DB
    CHECK --> OUT
    DB --> OUT
    MCP -->|"reads"| BUGS
    BUGS --> OUT

    classDef guard fill:#0f3d2e,stroke:#34d399,color:#ffffff
    classDef sarvam fill:#3a2a12,stroke:#ffac4a,color:#ffffff
    classDef store fill:#1f2937,stroke:#9ca3af,color:#ffffff
    classDef verdict fill:#4a1a1d,stroke:#ff5a5f,color:#ffffff
    class SHIELD,DSP guard
    class CW,LLM,MAYURA,DICTATE,DOC,AGENT,TTS,DUB,ASR,JUDGE sarvam
    class DB,BUGS store
    class OUT verdict
```

Amber is a Sarvam product, green is a check of our own. The UI also opens the saved evidence directly.

After any of these steps, Prism scores the script, translation or transcript, Token Factory compares two texts by meaning, and Content Studio dubs the audio.

```text
frontend/  React 19 + Vite 7 + Tailwind 4 (TypeScript)
   │  /api/*
   ▼
backend/   FastAPI on 127.0.0.1:8787, also serves frontend/dist when it is built
   ├─ app/sarvam.py    every call to Sarvam, through the official SDKs (embeddings: plain HTTP)
   ├─ app/director.py  Sarvam 105B prompts, and checks on its answers
   ├─ app/quality.py   Prism questions and verdicts, cosine similarity, second opinions
   ├─ app/voice_agent.py  personas and the reply step of a voice agent turn
   ├─ app/cowork.py    the voice QA audit, and the MCP server behind the Cowork connector
   ├─ app/shield.py    cleans a script before synthesis, and lists every edit
   ├─ app/postflight.py  checks the audio for silence, buzz and clipping (NumPy)
   ├─ app/findings.py  the matrix, bug list and report, from the saved runs in evidence_*.json
   ├─ app/bug_catalog.py  the text of the 18 bugs
   ├─ app/showcase.py  saved before and after pairs, and a saved voice agent conversation
   ├─ app/dubbing.py   dubbing jobs: polling, saving and expiry
   ├─ app/script.py    tag protection for translation, cleaning and splitting of scripts
   ├─ app/uploads.py   type, size, page and length checks on uploads
   ├─ app/limits.py    per-IP rate limits and body size limits
   ├─ app/metrics.py   tag stripping, normalization, WER/CER, tag-leak detection
   ├─ app/audio.py     WAV joining, and splitting at quiet points for the 30 s ASR limit
   ├─ app/store.py     SQLite run history + WAV clips in backend/data/ (gitignored)
   ├─ app/catalog.py   languages, voices, tags and preset scripts
   ├─ app/torture.py   the torture probes: markup, codes, wrong language codes, long scripts
   └─ app/config.py    settings from .env.local, scrubbing of upstream messages
shared/    test cases for the Shield, used by the backend and the frontend
cowork/    SKILL.md and openapi.json for Sarvam Cowork
```

Besides the endpoints above there are `GET /api/health`, `GET /api/catalog`, `GET /api/benchmarks` and `GET /api/clips/{id}.wav`.

**Tags in translation.** Tags are swapped for numbered markers before the text goes to Mayura, and put back afterwards. If a marker comes back missing, repeated or out of order, the text between the tags is translated piece by piece instead, so a tag is never lost.

**Secrets.** The API key and the TTS model ID stay on the server. They are read from the gitignored `.env.local`, and upstream text is scrubbed of both before it is logged, stored or returned. A test scans every committable file to keep them out of the repo.

**Dubbing.** Sarvam bills ₹40 per minute of audio, so a clip may be 30 seconds long at most and the app starts at most 10 jobs per day. FFmpeg decodes each clip to measure its real length, and only the sound is sent. Jobs run with `editor_flow=False`, because `True` doubles the price. Visitors get an ID made by this app, never a Sarvam job ID. A video comes back as dubbed audio, not as video.

**Uploads.** Recordings, clips and documents go to Sarvam for processing and are not stored by this app. Dubbed audio is stored under an unguessable ID, and deleted when the first new dub starts after 24 hours. Synthesized clips and stress-test runs are stored, and every visitor can see the runs.

## 11-language benchmark

One live round trip per language on 25 December 2026, using the showcase preset named in the table:

| Language | Preset | WER | CER | Tag leaks | TTS latency | ASR latency |
| --- | --- | --- | --- | --- | --- | --- |
| Hindi | `hi-secret` | 5.3% | 1.7% | 0 | 1.65 s | 0.36 s |
| English (India) | `en-midnight-cat` | 5.6% | 1.3% | 0 | 1.70 s | 0.37 s |
| Bengali | `bn-festival` | 6.2% | 1.4% | 0 | 1.71 s | 0.37 s |
| Tamil | `ta-journey` | 6.2% | 2.0% | 0 | 1.75 s | 0.38 s |
| Telugu | `te-sleeping-baby` | 0.0% | 0.0% | 0 | 1.71 s | 0.39 s |
| Gujarati | `gu-guests` | 0.0% | 0.0% | 0 | 1.32 s | 0.38 s |
| Kannada | `kn-village-fair` | 0.0% | 0.0% | 0 | 1.39 s | 0.37 s |
| Malayalam | `ml-feast` | 0.0% | 0.0% | 0 | 1.29 s | 0.32 s |
| Marathi | `mr-forest-story` | 0.0% | 0.0% | 0 | 2.27 s | 0.37 s |
| Punjabi | `pa-mela` | 13.3% | 4.1% | 0 | 1.26 s | 0.34 s |
| Odia | `od-pitha` | 0.0% | 0.0% | 0 | 1.36 s | 0.40 s |
| **Average** | | **3.3%** | **1.0%** | **0 total** | **1.58 s** | **0.37 s** |

These are single runs of short scripts (10 to 20 words), so one word moves WER by 5 to 10 points. The remaining errors are mostly spelling variants of the same speech, such as "neighbour" and "neighbor" or ਸਤ and ਸਤਿ. Latency was measured from one machine in India.

Repeat the sweep against a running backend with `cd backend && .venv/bin/python scripts/sweep.py`. It uses paid API credits.

## Day 2 stress probes

The first three rows are ten scripts in `catalog.py`. The others are the torture probes in `torture.py`, which score a `verbatim` transcript against the script in spoken words. All ran live on 26 December 2026:

| Category | Probes | Tag leaks | Average WER (adjusted) | Result |
| --- | --- | --- | --- | --- |
| Tag stacking | 5 | 3 | 11.3% (11.3%) | Closing sound tags leak. Two emotion tags in a row keep only the last |
| Code-switching | 3 | 0 | 3.9% (0.0%) | Hinglish, Tanglish and Benglish in mixed script were all recognised |
| Numbers and currency | 2 | 0 | 51.6% (42.0%) | 14 of 14 values spoken correctly. The WER is a difference in writing |
| Markup from an LLM | 3 | 2 | 38.0% (38.0%) | `##`, `<b>` and `<>` are spoken. `**`, wrong case and unclosed tags are handled |
| OTPs, UPI IDs and codes | 4 | 0 | 6.2% (6.2%) | OTPs, phone numbers and GSTIN are right. `IND` is misspelled |
| Same script, other voices | 3 | 0 | 4.8% (4.8%) | 2 of 3 clips have a wrong code |
| Wrong language code | 2 | 0 | 16.0% (16.0%) | The words are fine, the numbers change language |
| Long scripts | 2 | 0 | 3.9% (3.9%) | No word lost in 27 seconds |
| Mayura to speech | 2 | 0 | 6.8% (6.8%) | Values survive, but Mayura deletes both tags |

Two later suites cover prosody, very short and long scripts, repeated requests, five tags in each of 8 languages, and native numerals. A replay of another tester's cases is included too. All 18 bugs are in [FINDINGS.md](FINDINGS.md).

`GET /api/findings/matrix` serves all 76 saved clips as data: categories with their runs, and findings with request IDs. `GET /api/findings/bugs` serves the bug list with waveform markers and disagreement chains, `/api/findings/languages` the results by language, and `/api/findings/export.md` one Markdown report to download. A run's `audio_url` is null if its clip is not on that server. Repeat the probes with `cd backend && .venv/bin/python scripts/day2_probe.py` (one Bulbul and two Saaras calls each, paid), or `scripts/day2_torture_probe.py` (one of each, with a limit on calls).

### Working with a run

Open a run and choose **Copy bug report** for a Markdown report with the clip, request ID, transcript and metrics. **Diagnose with Sarvam 105B** suggests a rewrite. **Apply fix & retest** runs it in the same voice and compares WER and leak counts. **Second opinion (Token Factory)** asks an open-weight model to judge the same run and shows whether it agrees with Sarvam 105B. Live tests and retests use credits and save scripts, transcripts and audio to public history. Keep sensitive text out of tests.

## Run it yourself

You need Python 3.12+ and Node 20.19+. Dubbing also needs `ffmpeg` on the server.

**1. Get the code and add your key.** Set `SARVAM_API_KEY` and `SARVAM_TTS_MODEL` in `.env.local`. Git ignores that file.

```bash
git clone https://github.com/ayushneekhar/sarvam-voice-bench.git
cd sarvam-voice-bench
cp .env.example .env.local
```

**2. Build the page and start the server.**

```bash
(cd frontend && npm ci && npm run build)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787
```

**3. Open http://localhost:8787** and choose **Synthesize**.

**No key?** Run only `cd frontend && npm ci && npm run dev` and open http://localhost:5173 for a simulated demo. The same command is the development server: it sends `/api` to the backend on port 8787.

Run the tests, which never call Sarvam:

```bash
cd backend && .venv/bin/pytest
cd ../frontend && npm run typecheck && npm test && npm run build
```

## Deployment

Build the frontend, and the backend serves the whole app on one port:

```bash
cd frontend && npm run build
cd ../backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787
```

- Endpoints that cost money share a limit of 20 requests per minute and 60 per hour for each IP. Change it with `RATE_LIMIT_PER_MINUTE` and `RATE_LIMIT_PER_HOUR` in `.env.local`; 0 turns a limit off. `GLOBAL_DAILY_LIMIT` (250) caps paid calls per UTC day for all visitors together, and `DUBBING_DAILY_LIMIT` (10) caps dubbing jobs within it. Counts per IP are kept in memory, so run one worker.
- Behind a Cloudflare Tunnel on the same machine, visitors are told apart by `CF-Connecting-IP`. The header is ignored on connections from anywhere else.
- Optional videos in `backend/static/` are served at `/demo-v3.mp4`, `/demo-v2.mp4`, `/demo.mp4`, `/checkpoint2.mp4` and `/checkpoint3.mp4`.

### Power-cut-proof static mirror (Cloudflare Pages / GitHub Pages)

Build a 100% self-contained static site in `dist-static/` with zero Python dependencies — bundling the built frontend, all public saved WAV clips, videos (`/demo-v3.mp4`, `/checkpoint3.mp4`), static `/api/*` JSON files, and Cloudflare Pages `_headers` / `_redirects` so every finding, clip, comparison, Ear Test, and client-side Preflight Shield stays online with **no backend server**:

```bash
python3 scripts/build_static_mirror.py
# Deploy dist-static/ directly to Cloudflare Pages (wrangler pages deploy dist-static) or GitHub Pages
```
