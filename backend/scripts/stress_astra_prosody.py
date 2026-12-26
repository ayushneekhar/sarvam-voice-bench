"""Live prosody suite. Run from backend with --live, then replay offline without flags."""

import argparse
import array
import base64
import json
import math
import statistics
import sys
import time
import uuid
from datetime import UTC, datetime
from itertools import groupby
from pathlib import Path

from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import audio, config, metrics, store
from app.catalog import VOICES

CLIPS = config.DATA_DIR / "clips"
CACHE = config.DATA_DIR / "astra"
LIMIT = 25
OPTIONS = {"max_retries": 0, "timeout_in_seconds": config.UPSTREAM_TIMEOUT_S}
LONG = (
    "After sunrise, the station was almost empty. A porter opened the gate and waved us through. "
    "We found a window seat near the front of the train. Outside, the city slowly gave way to fields. "
    "At the first stop, a woman in a blue coat brought us tea. The children counted bridges until "
    "the rain began. By noon, we could see the sea beyond the hills. We packed our bags and checked "
    "the seats for anything we had left behind. A little dog was waiting for us on the platform. "
    "Our final stop was Silver Lake."
)
SCRIPT = "<shout> अरे वाह! We won! [LAUGH] <whisper> किसी को मत बताना।"
PUNCTUATION = {
    "ellipsis": "Wait... are you sure... really?",
    "dash": "The payment—all ₹5,000—failed.",
    "what": "What?!",
    "seriously": "Seriously!!!",
    "aside": "Your train (number 12951) is delayed.",
    "caps": "DO NOT press cancel right now.",
}
BOUNDARY = {
    "ok": "Ok.",
    "question": "?",
    "laugh": "[LAUGH]",
    "whisper": "<whisper>Hi",
    "whitespace": "First line.\n\n\nSecond line.\tThird.",
    "long": LONG,
}


def probes():
    for category, cases in (("punctuation", PUNCTUATION), ("boundary", BOUNDARY)):
        for name, text in cases.items():
            yield name, category, text, "en-IN", "aparna_en_companion"
    for n in range(1, 4):
        yield f"repeat-{n}", "determinism", SCRIPT, "hi-IN", "ishita_enhi_companion"
    for speaker in ("ishita_enhi_customer_expressive", "shubh_enhi_ads", "simran_enhi_companion"):
        yield speaker, "speaker", SCRIPT, "hi-IN", speaker


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


class Run:
    """Reserve each attempt on disk before sending. A restart must never silently rebill."""

    def __init__(self, live):
        self.settings = config.get_settings()
        self.client = None
        if live:
            if not self.settings.live_configured:
                sys.exit("Missing Sarvam configuration")
            CACHE.mkdir(parents=True, exist_ok=True)
            CLIPS.mkdir(parents=True, exist_ok=True)
            self.client = SarvamAI(api_subscription_key=self.settings.api_key)

    def call(self, name, params, request):
        path = CACHE / f"{name}.json"
        if path.exists():
            try:
                result = json.loads(path.read_text())
            except json.JSONDecodeError:
                sys.exit(f"Attempt already reserved for {name}. Check the incomplete checkpoint.")
            if result.get("params") != params:
                sys.exit(f"Check incomplete or changed probe {name} before continuing")
            if result["status"] in (401, 402, 403, 429):
                sys.exit("Stopped on cached account or rate limit error")
            return result
        if not self.client:
            sys.exit(f"Missing {name}. Use --live to spend credits.")
        if len(list(CACHE.glob("*.json"))) >= LIMIT:
            sys.exit("Call budget exhausted")
        path.touch(exist_ok=False)
        result = {"params": params, "created_at": datetime.now(UTC).isoformat()}
        started = time.perf_counter()
        try:
            response = request(self.client)
        except ApiError as exc:
            body = exc.body
            if hasattr(body, "model_dump"):
                body = body.model_dump()
            body = body if isinstance(body, dict) else {}
            detail = body.get("error") or body
            rid = body.get("request_id") or (exc.headers or {}).get("x-request-id")
            if isinstance(detail, dict):
                rid = rid or detail.get("request_id")
                detail = detail.get("message")
            result.update(status=exc.status_code, request_id=rid, error=str(detail))
        except Exception as exc:  # noqa: BLE001 - SDK exceptions can quote private settings.
            sys.exit(f"{name} failed ({type(exc).__name__}). Attempt reserved.")
        else:
            data = response.data
            result.update(status=response.status_code, request_id=data.request_id)
        result["latency_ms"] = round((time.perf_counter() - started) * 1000)
        if "error" not in result:
            if name.startswith("tts-"):
                clip = uuid.uuid4().hex
                wav = audio.join_wavs([base64.b64decode(p) for p in data.audios or []])
                if wav:
                    (CLIPS / f"{clip}.wav").write_bytes(wav)
                result.update(id=clip, warnings=data.warnings or [], audio=bool(wav))
            else:
                result.update(
                    transcript=data.transcript or "",
                    words=[w.model_dump() for w in data.words or []],
                )

        # Scrub every upstream string, including ASR output and non-2xx details.
        def scrub(value):
            if isinstance(value, str):
                return self.settings.scrub(value)
            if isinstance(value, list):
                return [scrub(item) for item in value]
            if isinstance(value, dict):
                return {key: scrub(item) for key, item in value.items()}
            return value

        result = scrub(result)
        save(path, result)
        print(name, result["status"], result["latency_ms"], flush=True)
        if result["status"] in (401, 402, 403, 429):
            sys.exit("Stopped on account or rate limit error")
        return result

    def synthesize(self):
        voices = {v["id"] for v in VOICES}
        results = {}
        for name, category, text, lang, speaker in probes():
            assert speaker in voices and len(text) <= config.MAX_TEXT_CHARS
            params = {"text": text, "language_code": lang, "speaker": speaker}
            results[name] = self.call(
                f"tts-{name}",
                params,
                lambda client, params=params: client.text_to_speech.with_raw_response.convert(
                    **params,
                    model=self.settings.tts_model,
                    output_audio_codec="wav",
                    request_options=OPTIONS,
                ),
            )
        return results

    def recognize(self, group, clips, lang):
        """Separate short WAVs with silence and retain timestamps for checking boundaries."""
        spans = []
        parts = []
        mode = "verbatim" if lang == "en-IN" else "codemix"
        offset = 0
        rate = None
        for name, wav in clips:
            params, frames = audio._read(wav)
            if rate and rate != params.framerate:
                sys.exit("Cannot join different sample rates")
            rate = params.framerate
            assert params.sampwidth == 2 and params.nchannels == 1
            if parts:
                gap = rate // 4
                parts.append(audio.pcm_wav(bytes(2 * gap), rate))
                offset += gap
            parts.append(wav)
            spans.append((name, offset / rate, (offset + len(frames) // 2) / rate))
            offset += len(frames) // 2
        if offset > 29.9 * rate:
            sys.exit(f"{group} too long for one request")
        joined = audio.join_wavs(parts)
        result = self.call(
            f"asr-{group}",
            {"spans": [list(span) for span in spans], "mode": mode, "language": lang},
            lambda client: client.speech_to_text.with_raw_response.transcribe(
                file=("clip.wav", joined, "audio/wav"),
                model=config.ASR_MODEL,
                mode=mode,
                language_code=lang,
                timestamp_granularity="word",
                request_options=OPTIONS,
            ),
        )
        if "error" in result:
            sys.exit(f"ASR failed for {group}, see scrubbed checkpoint")
        return result

    def batches(self, tts):
        clips = {
            name: store.clip_path(row["id"]).read_bytes()
            for name, row in tts.items()
            if row.get("audio")
        }
        for n in range(1, 4):
            name = f"repeat-{n}"
            if name in clips:
                yield self.recognize(name, [(name, clips[name])], "hi-IN")
        for group, category, lang in (
            ("speakers", ("speaker",), "hi-IN"),
            ("short", ("punctuation", "boundary"), "en-IN"),
        ):
            selected = [
                (name, clips[name])
                for name, kind, *_ in probes()
                if kind in category and name in clips and name != "long"
            ]
            if selected:
                yield self.recognize(group, selected, lang)
        if "long" in clips:
            for i, part in enumerate(audio.split_for_asr(clips["long"])):
                yield self.recognize(f"long-{i}", [("long", part)], "en-IN")


def transcripts(batches):
    """Attribute whole words by midpoint. Refuse ambiguous timestamps in the spacer."""
    results = {}
    for batch in batches:
        spans = batch["params"]["spans"]
        timings = {name: [] for name, _, _ in spans}
        if len(spans) == 1:
            timings[spans[0][0]] = [
                (w["start"], w["end"])
                for w in batch["words"]
                if w["start"] is not None and w["end"] is not None
            ]
            pieces = {spans[0][0]: batch["transcript"].strip()}
        else:
            words = {name: [] for name, _, _ in spans}
            for word in batch["words"]:
                if word["start"] is None or word["end"] is None:
                    sys.exit("Untimed ASR word. Review the batch before exporting.")
                middle = (word["start"] + word["end"]) / 2
                match = next((span for span in spans if span[1] <= middle < span[2]), None)
                if match is None:
                    sys.exit("ASR word in a spacer. Review the batch before exporting.")
                name, start, _ = match
                timings[name].append((word["start"] - start, word["end"] - start))
                words[name].append(word["text"])
            pieces = {n: " ".join(w) for n, w in words.items()}
            if metrics.normalize(" ".join(pieces.values())) != metrics.normalize(
                batch["transcript"]
            ):
                sys.exit("Word timestamps do not cover the transcript")
        for name, text in pieces.items():
            row = results.setdefault(name, {"text": "", "latency": 0, "ids": []})
            row["text"] = (row["text"] + " " + text).strip()
            row["latency"] += batch["latency_ms"]
            row["ids"].append(batch["request_id"])
            # A split passage has two independent time origins.
            row["timings"] = timings[name] if len(row["ids"]) == 1 else []
    return results


def level(samples):
    power = sum(x * x for x in samples) / len(samples)
    return round(10 * math.log10(max(power, 1) / 32768**2), 2)


def acoustics(wav, timings=(), expressive=False):
    params, frames = audio._read(wav)
    assert params.sampwidth == 2 and params.nchannels == 1
    rate = params.framerate
    samples = array.array("h", frames)
    if sys.byteorder != "little":
        samples.byteswap()
    window = round(rate * 0.02)
    quiet = []
    starts = range(0, len(samples), window)
    for silent, group in groupby(starts, lambda i: level(samples[i : i + window]) < -45):
        if silent:
            indices = list(group)
            quiet.append((indices[0], min(indices[-1] + window, len(samples))))
    tail = len(samples) - quiet[-1][0] if quiet and quiet[-1][1] == len(samples) else 0
    aligned = {}
    if timings:
        onset = round(timings[0][0] * rate)
        aligned["first_word_ms"] = round(onset * 1000 / rate)
        if onset > 0:
            aligned["before_word_dbfs"] = level(samples[:onset])
    if expressive and len(timings) >= 6:
        # The two Hindi words at the start and four at the end flank the English phrase.
        for tag, segment in (("shout", timings[:2]), ("whisper", timings[-4:])):
            start, stop = round(segment[0][0] * rate), round(segment[-1][1] * rate)
            if 0 <= start < stop <= len(samples):
                aligned[f"{tag}_dbfs"] = level(samples[start:stop])
    hits = [round(i / rate, 4) for i, x in enumerate(samples) if abs(x) >= 0.999 * 32768]
    return {
        "seconds": len(samples) / rate,
        "peak": round(max(map(abs, samples), default=0) / 32768, 6),
        "hits_s": hits,
        "silent": tail == len(samples),
        **aligned,
        "tail_ms": round(tail * 1000 / rate),
        "quiet_ms": [
            [round(a * 1000 / rate), round(b * 1000 / rate)] for a, b in quiet if b - a >= rate / 10
        ],
    }


def summarize(rows):
    repeats = [r for r in rows if r["category"] == "determinism"]
    speakers = repeats[:1] + [r for r in rows if r["category"] == "speaker"]
    if len(repeats) == 3:
        for key in ("seconds", "wer", "tts_latency_ms"):
            values = [r[key] for r in repeats]
            print(
                key,
                "min/median/max",
                min(values),
                statistics.median(values),
                max(values),
                "population variance",
                statistics.pvariance(values),
            )
    if speakers:
        lengths = [r["seconds"] for r in speakers]
        print("Speaker range (s)", min(lengths), max(lengths))


def main(live, export):
    run = Run(live)
    tts = run.synthesize()
    heard = transcripts(run.batches(tts))
    evidence, measurements = [], []
    for name, category, text, lang, speaker in probes():
        speech = tts[name]
        if not speech.get("audio"):
            print(name, speech["status"], speech["request_id"], speech.get("error", "No WAV"))
            continue
        result = heard[name]
        transcript = result["text"]
        evidence.append(
            {
                "probe_id": name,
                "category": category,
                "title": name.replace("_", " ").title(),
                "id": speech["id"],
                "created_at": speech["created_at"],
                "language_code": lang,
                "speaker": speaker,
                "raw_text": text,
                "asr_transcript": transcript,
                "tts_latency_ms": speech["latency_ms"],
                "asr_latency_ms": result["latency"],
                "warnings": speech["warnings"],
                "request_id": speech["request_id"],
                "verbatim_transcript": transcript if lang == "en-IN" else None,
            }
        )
        row = dict(
            probe_id=name,
            category=category,
            tts_latency_ms=speech["latency_ms"],
            asr_ids=result["ids"],
            **store.score(text, transcript),
            **acoustics(
                store.clip_path(speech["id"]).read_bytes(), result["timings"], text == SCRIPT
            ),
        )
        measurements.append(row)
        print(json.dumps(row, ensure_ascii=False))
    summarize(measurements)
    if export:
        save(config.BACKEND_DIR / "app/evidence_astra.json", evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Spend up to 25 calls including cache")
    parser.add_argument("--export", action="store_true", help="Write Day 2 format evidence")
    args = parser.parse_args()
    main(args.live, args.export)
