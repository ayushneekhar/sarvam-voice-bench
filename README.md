# Sarvam Voice Lab

An expressive Indian TTS studio and a speech round-trip stress bench, built for the **Sarvam Year-End Hackathon** (Dec 25–30).

Write a script with emotion and sound tags, hear it in **Sarvam's latest TTS model**, then send the audio back through **Sarvam Saaras ASR** to measure what survived: word error rate, character error rate, and whether any tag was read out loud instead of performed.

```text
<excited> यार, weekend का plan final हो गया! [LAUGH]
<angry> लेकिन तुमने phone क्यों नहीं उठाया?
<happy> चलो, अब जल्दी से cab book करो।
```

## Features

- **Expressive Studio.** A script editor with live tag highlighting and one-click insertion of emotions (`<happy>`, `<sad>`, `<angry>`, `<excited>`, `<whisper>`, `<fear>`, `<shout>`) and sounds (`[LAUGH]`, `[SIGH]`, `[COUGH]`, `[CRY]`, `[GIGGLE]`). Pick a language and voice, synthesize, and play the clip with a waveform player.
- **WER & Tag-Leak Stress Bench.** Each run synthesizes the tagged script, transcribes the audio with Saaras, and scores the transcript against the script with the tags removed. A tag leak is a tag word the ASR heard that the script doesn't contain, for example "calm" in the transcript of `<calm> Welcome back`. Every run is saved with its clip, and the bench shows per-language averages and a word-level diff.
- **11 Indian languages.** Hindi, English (India), Bengali, Tamil, Telugu, Gujarati, Kannada, Malayalam, Marathi, Punjabi and Odia, plus code-mixed Hinglish.
- **Multilingual Showcase.** Ready-made scripts per language (a Tamil surprise, a Telugu match day, a Marathi night in the forest) and a probe script of unsupported tags for leak testing.
- **Demo mode.** Without a backend or API key, the frontend runs on a bundled sample clip and simulated bench results, so the UI can be explored offline.

## Day 1 smoke benchmark

One Hinglish round trip (the script above, `hinglish-weekend` preset):

| WER  | CER  | Tag leaks | TTS latency | ASR latency |
| ---- | ---- | --------- | ----------- | ----------- |
| 5.0% | 2.6% | 0         | 1.63 s      | 0.49 s      |

This is a single run. A sweep across all 11 languages is planned for Day 2.

## Architecture

```text
frontend/  React 19 + Vite 7 + Tailwind 4 (TypeScript)
   │  /api/* (Vite dev proxy)
   ▼
backend/   FastAPI on 127.0.0.1:8787
   ├─ app/sarvam.py    TTS + Saaras ASR calls through the official sarvamai SDK
   ├─ app/metrics.py   tag stripping, normalization, WER/CER, tag-leak detection
   ├─ app/audio.py     WAV joining, and splitting at quiet points for ASR's 30 s limit
   ├─ app/store.py     SQLite run history + WAV clips in backend/data/ (gitignored)
   ├─ app/catalog.py   languages, voices, tags and preset scripts
   └─ app/config.py    settings from .env.local, scrubbing of upstream messages
```

| Endpoint                  | Purpose                                      |
| ------------------------- | -------------------------------------------- |
| `GET /api/health`         | Whether the API key and model are configured |
| `GET /api/catalog`        | Languages, voices, tags, presets             |
| `POST /api/synthesize`    | Text to speech                               |
| `POST /api/stress-test`   | TTS → ASR round trip, scored and saved       |
| `GET /api/benchmarks`     | Saved runs and aggregate metrics             |
| `GET /api/clips/{id}.wav` | Audio of a saved run                         |

The API key and model ID stay on the server. They are read from the gitignored `.env.local`, and every upstream error or warning is scrubbed of both before it is logged, stored or returned. A test scans every committable file to keep them out of the repo.

## Quick start

Requirements: Python 3.12+, Node 20.19+, and a Sarvam API key.

```bash
git clone https://github.com/ayushneekhar/sarvam-voice-bench.git
cd sarvam-voice-bench
cp .env.example .env.local   # then add your SARVAM_API_KEY and SARVAM_TTS_MODEL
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
npm install
npm run dev   # http://localhost:5173, proxies /api to the backend
```

Tests and build:

```bash
cd backend && .venv/bin/pytest
cd frontend && npm run typecheck && npm run build
```

## Roadmap

- Day 2: public deployment with rate limiting and a passcode guard, and a benchmark sweep across all 11 languages.
