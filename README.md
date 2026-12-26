# Catch what your voice model says by mistake.

**[Open the live demo](https://bulbul.neekhar.dev)** · [Watch the video](https://bulbul.neekhar.dev/demo-v2.mp4) · [Read the findings](FINDINGS.md) · [Get the Cowork skill](cowork/SKILL.md)

Sarvam Voice Lab uses 11 Sarvam products to test speech in 11 Indian languages. It speaks a tagged script, transcribes the clip, and shows every word and tag that went wrong. Choose **Hear a real tag leak** in Studio to replay the saved Bulbul clip and inspect its Saaras transcript for free.

## Top Beta Tester Findings

1. **Unsupported tags leaked with zero API warnings.** In a probe with `<calm>`, `<surprised>`, `[GASP]` and `[CHUCKLE]`, Saaras heard “less than calm, greater than” and “H S P”. All 4 tags were spoken, and word error rate (WER) reached **87.5%**.
2. **Six languages scored 0% WER.** The 11-language baseline averaged **3.3% WER** with no detected tag leaks. Each language had one short script.
3. **Closing sound tags leak too (Day 2).** `[/LAUGH]` was spoken as “By LA” in 2 of 2 clips and `[/SIGH]` as “By”, with no API warning, while `</whisper>` stayed silent. `sarvam-105b-conversations` wrote closing tags twice (`[/happy]`, `</excited>`), once although its prompt forbids them, so a voice agent can run into this.
4. **Order codes and UPI IDs come out with wrong letters (Day 2).** `IND-2026-049` was spelled “I D N” or “I D A” in 4 of 5 clips, across 3 voices. One clip ended `demo@okicici` with an extra C. The digits were always right, and there was no API warning.
5. **Markdown and HTML are spoken (Day 2).** `## Your appointment` became “hashtag hashtag your appointment”, and `<b>` became “less than b greater than”. LLMs write both, so strip them before synthesis.
6. **Numbers follow the language code, and Saaras can hide it (Day 2).** An English sentence sent as `hi-IN` said ₹12,450 in Hindi. Saaras wrote it in English, so the clip scored 0% WER. A local Whisper model caught it.
7. **A perfect payment receipt scored 96% WER (Day 2).** All 14 amounts, dates and abbreviations were spoken correctly in English and Hindi. Saaras wrote the English ones as words, so WER measured spelling, not speech.
8. **Code-switching works in mixed script (Day 2).** Hinglish, Tanglish and Benglish scored 0% adjusted WER. Romanized Hinglish scores poorly instead, because Saaras writes the Hindi words in Devanagari. Check the audio and compare Saaras with Dictate, which edits speech into finished text.

Open a run and choose **Copy bug report** for a Markdown report with the clip, request ID, transcript and metrics. **Diagnose with Sarvam 105B** suggests a rewrite. **Apply fix & retest** runs it in the same voice and compares WER and leak counts. **Second opinion (Token Factory)** asks an open-weight model to judge the same run and shows whether it agrees with Sarvam 105B. Live tests and retests use credits and save scripts, transcripts and audio to public history. Keep sensitive text out of tests.

## Set it up in a minute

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
cd ../frontend && npm run typecheck && npm run build
```

## All 11 Sarvam products

Every call to Sarvam is in [`backend/app/sarvam.py`](backend/app/sarvam.py), in the function named here. One `SARVAM_API_KEY` covers products 1 to 10 (including the live `sarvam-105b-conversations` Voice Agents pipeline), while optional hosted Samvaad credentials enable the hosted Voice Agents engine and **Cowork** agents connect inbound over HTTPS via the live remote MCP server (`POST /api/cowork/mcp`) and `cowork/SKILL.md`.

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
| 10 | **Voice Agents** (Samvaad) | *Expressive Voice Agent Stress Tester*: a persona answers in tagged speech, and every line is transcribed again and checked for WER, tag leaks and latency. See [how it works](#voice-agents) for what is live and what needs a key | *Voice Agent* tab | `GET /api/voice-agent/personas`, `POST /api/voice-agent/turn` | `agent_reply()`, `hosted_agent_reply()`, personas in `voice_agent.py` |
| 11 | **Cowork** | *Cowork Connector*: a Cowork agent runs the voice QA audit every day, checks for tag leaks and drafts bug reports. See [how to connect it](#cowork) | Findings → *Cowork Connector* | `POST /api/cowork/mcp`, `POST /api/cowork/audit` | `cowork.py`, [`cowork/SKILL.md`](cowork/SKILL.md) |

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

## Shield and Postflight

**Shield** cleans a script before synthesis. It removes Markdown, HTML, closing sound tags and tags that the voice does not know, and warns about codes, UPI IDs, stacked emotions, a wrong language code and Gujarati years. It is a set of regular expressions, takes about 0.1 ms, and lists every edit in `shield_result`. It is on for `/api/synthesize`, `/api/stress-test` and `/api/voice-agent/turn`. **Send `"shield": false` to hear what the markup does.** The frontend has the same rules, and both are tested against [`shared/shield_cases.json`](shared/shield_cases.json).

```bash
curl -s localhost:8787/api/shield/preview -H 'Content-Type: application/json' \
  -d '{"text": "## Hi <b>there</b> [/LAUGH]"}'   # free, calls nothing
```

**Postflight** checks the audio of every new clip for faults that WER cannot see: silence of over 600 ms inside the script, a buzz before the first word, clipping, and loudness. The report is in `postflight`, with regions to mark on the waveform.

Four failing scripts, synthesized again after the Shield (one take each, `GET /api/shield/examples`):

| Script | WER before | WER after |
| --- | --- | --- |
| Markdown and HTML | 92.9% | 0.0% |
| Closing `[/LAUGH]` | 25.0% | 0.0% |
| Four unsupported tags | 87.5% | 0.0% |
| `<break time="1s"/>` | 300.0% | 0.0%, but without the pause |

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

## Architecture

```text
 prompt ──► Sarvam 105B ──┐
 voice ───► Dictate ──────┤
 PDF/image ► Document AI ─┼─► tagged script ──► Bulbul ──► audio ──► Saaras ──► WER, CER, tag leaks
                          │      ▲    │                      │                         │
                          │      └────┘                      └─► Dictate (compare)     ▼
                          │      Mayura                                   Sarvam 105B diagnosis
                          └◄───────────────────── suggested rewrite ◄──────────────────┘
```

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

## Deployment

Build the frontend, and the backend serves the whole app on one port:

```bash
cd frontend && npm run build
cd ../backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787
```

- Endpoints that cost money share a limit of 20 requests per minute and 60 per hour for each IP. Change it with `RATE_LIMIT_PER_MINUTE` and `RATE_LIMIT_PER_HOUR` in `.env.local`; 0 turns a limit off. `GLOBAL_DAILY_LIMIT` (250) caps paid calls per UTC day for all visitors together, and `DUBBING_DAILY_LIMIT` (10) caps dubbing jobs within it. Counts per IP are kept in memory, so run one worker.
- Behind a Cloudflare Tunnel on the same machine, visitors are told apart by `CF-Connecting-IP`. The header is ignored on connections from anywhere else.
- An optional `backend/static/demo.mp4` is served at `/demo.mp4`.
