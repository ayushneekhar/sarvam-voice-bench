"""One live stress test per language against a running backend, as a Markdown table.

    .venv/bin/python scripts/sweep.py [http://127.0.0.1:8787] [--promote]

Every run uses paid API credits and is saved in the bench history as a community run.
With --promote, the new runs replace the benchmark suite behind the headline numbers. That
needs a backend that uses the database of this checkout.
"""

import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import store  # noqa: E402
from app.catalog import sweep_presets  # noqa: E402


def main(base_url: str, promote: bool) -> None:
    with httpx.Client(base_url=base_url, timeout=200) as client:
        catalog = client.get("/api/catalog").raise_for_status().json()
        rows = []
        for language, preset in zip(catalog["languages"], sweep_presets()):
            body = {key: preset[key] for key in ("text", "language_code", "speaker")}
            body |= {"preset_id": preset["id"], "shield": False}  # the baseline is sent as written
            response = client.post("/api/stress-test", json=body)
            if response.is_error:
                sys.exit(f"{language['name']}: HTTP {response.status_code} {response.text}")
            run = response.json()
            rows.append(run)
            print(f"{language['name']}\n  {run['expected_text']}\n  {run['asr_transcript']}",
                  file=sys.stderr)  # fmt: skip

    if promote:
        store.promote_baseline([run["id"] for run in rows])

    print("| Language | Preset | WER | CER | Tag leaks | TTS latency | ASR latency |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for language, run in zip(catalog["languages"], rows):
        print(
            f"| {language['name']} | `{run['preset_id']}` | {run['wer']:.1%} | {run['cer']:.1%} "
            f"| {len(run['leaked_tags'])} | {run['tts_latency_ms'] / 1000:.2f} s "
            f"| {run['asr_latency_ms'] / 1000:.2f} s |"
        )

    def mean(key: str) -> float:
        return sum(run[key] for run in rows) / len(rows)

    print(
        f"| **Average** | | **{mean('wer'):.1%}** | **{mean('cer'):.1%}** "
        f"| **{sum(len(run['leaked_tags']) for run in rows)} total** "
        f"| **{mean('tts_latency_ms') / 1000:.2f} s** | **{mean('asr_latency_ms') / 1000:.2f} s** |"
    )


if __name__ == "__main__":
    arguments = [argument for argument in sys.argv[1:] if argument != "--promote"]
    main(arguments[0] if arguments else "http://127.0.0.1:8787", "--promote" in sys.argv)
