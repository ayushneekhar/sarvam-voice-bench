# Catch what your voice model says by mistake.

[Open Sarvam Voice Lab](https://bulbul.neekhar.dev) · [Watch the demo](https://bulbul.neekhar.dev/demo-v2.mp4)

Test six Sarvam products across 11 Indian languages. Choose **Hear a real tag leak** in Studio to replay the saved Bulbul clip and inspect its Saaras transcript for free.

## Top 3 Beta Tester Findings

1. **Unsupported tags leaked with zero API warnings.** In a probe with `<calm>`, `<surprised>`, `[GASP]` and `[CHUCKLE]`, Saaras transcribed “less than calm, greater than”. The detector flagged both angle-bracket cues. Word error rate (WER) reached **87.5%**.
2. **Six languages scored 0% WER.** The 11-language baseline averaged **3.3% WER** with no detected tag leaks. Each language had one short script.
3. **Hinglish can sound right and score poorly.** A word written in Latin script and transcribed in Devanagari counts as a substitution. Check the audio and compare Saaras with Dictate, which edits speech into finished text.

[Read the detailed findings](FINDINGS.md)

Open a run and choose **Copy bug report** for a Markdown report with the clip, request ID, transcript and metrics. **Diagnose with Sarvam 105B** suggests a rewrite. **Apply fix & retest** runs it in the same voice and compares WER and leak counts. Live tests and retests use credits and save scripts, transcripts and audio to public history. Keep sensitive text out of tests.

## Six Sarvam products

| Product | What it does here | Endpoint |
| --- | --- | --- |
| **Bulbul** (text to speech) | Performs the tagged script in the chosen voice | `POST /api/synthesize` |
| **Saaras** (speech to text) | Transcribes the clip, so it can be scored against the script | `POST /api/stress-test` |
| **Mayura / Sarvam Translate** | Translates a script between the 11 languages and keeps every tag in place. Sarvam's language identification finds the source language | `POST /api/translate` |
| **Sarvam 105B** | *AI Script Director* writes or improves a tagged script. *Diagnose* explains why a run drifted or leaked tags and suggests a rewrite | `POST /api/direct-script`, `POST /api/analyze-run/{id}` |
| **Dictate** | Turns a voice recording into clean, punctuated script text. The bench can compare it with Saaras on the same clip | `POST /api/dictate` |
| **Document AI** | Reads the text of a PDF or image into the editor, split into parts that fit | `POST /api/extract-document` |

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

## Quick Start

Use Node 20.19+ and Python 3.12+. For a simulated demo, skip the backend and run only the frontend. For live speech, configure your Sarvam credentials locally.

```bash
git clone https://github.com/ayushneekhar/sarvam-voice-bench.git
cd sarvam-voice-bench
cp .env.example .env.local   # fill in the server settings locally
```

Backend:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787
```

Frontend, in a second terminal:

```bash
cd frontend
npm ci
npm run dev   # http://localhost:5173, proxies /api to the backend
```

Tests:

```bash
cd backend && .venv/bin/pytest
cd ../frontend && npm run typecheck && npm run build
```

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

```text
frontend/  React 19 + Vite 7 + Tailwind 4 (TypeScript)
   │  /api/*
   ▼
backend/   FastAPI on 127.0.0.1:8787, also serves frontend/dist when it is built
   ├─ app/sarvam.py    every call to Sarvam, through the official sarvamai SDK
   ├─ app/director.py  Sarvam 105B prompts, and checks on its answers
   ├─ app/script.py    tag protection for translation, cleaning and splitting of scripts
   ├─ app/uploads.py   type, size and page checks on uploads
   ├─ app/limits.py    per-IP rate limits and body size limits
   ├─ app/metrics.py   tag stripping, normalization, WER/CER, tag-leak detection
   ├─ app/audio.py     WAV joining, and splitting at quiet points for the 30 s ASR limit
   ├─ app/store.py     SQLite run history + WAV clips in backend/data/ (gitignored)
   ├─ app/catalog.py   languages, voices, tags and preset scripts
   └─ app/config.py    settings from .env.local, scrubbing of upstream messages
```

Besides the endpoints above there are `GET /api/health`, `GET /api/catalog`, `GET /api/benchmarks` and `GET /api/clips/{id}.wav`.

**Tags in translation.** Tags are swapped for numbered markers before the text goes to Mayura, and put back afterwards. If a marker comes back missing, repeated or out of order, the text between the tags is translated piece by piece instead, so a tag is never lost.

**Secrets.** The API key and the TTS model ID stay on the server. They are read from the gitignored `.env.local`, and upstream text is scrubbed of both before it is logged, stored or returned. A test scans every committable file to keep them out of the repo.

**Uploads.** Recordings and documents go to Sarvam for processing and are not stored by this app. Synthesized clips and stress-test runs are stored, and every visitor can see the runs.

## Deployment

Build the frontend, and the backend serves the whole app on one port:

```bash
cd frontend && npm run build
cd ../backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787
```

- Endpoints that cost money share a limit of 20 requests per minute and 60 per hour for each IP. Change it with `RATE_LIMIT_PER_MINUTE` and `RATE_LIMIT_PER_HOUR` in `.env.local`; 0 turns a limit off. Counts are kept in memory, so run one worker.
- Behind a Cloudflare Tunnel on the same machine, visitors are told apart by `CF-Connecting-IP`. The header is ignored on connections from anywhere else.
- An optional `backend/static/demo.mp4` is served at `/demo.mp4`.
