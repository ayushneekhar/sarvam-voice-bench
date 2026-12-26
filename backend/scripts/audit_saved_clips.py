"""Run Postflight over the clips of every saved run, and keep the reports for the findings.

    .venv/bin/python scripts/audit_saved_clips.py [CLIPS_FOLDER]

Free: it only reads WAVs. The reports go to app/evidence_postflight.json by clip ID, so that the
findings can mark a waveform on a server that does not have the clips.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, findings, postflight  # noqa: E402

if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else config.DATA_DIR / "clips"
    reports, missing = {}, []
    for clip_id in findings.evidence_clip_ids():
        path = folder / f"{clip_id}.wav"
        report = postflight.check(path.read_bytes()) if path.is_file() else None
        if report is None:
            missing.append(clip_id)
        else:
            reports[clip_id] = report
    if missing:
        sys.exit(f"Not saved. These clips are missing or unreadable in {folder}: {', '.join(missing)}")
    lines = ",\n".join(f'  "{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in reports.items())
    findings.POSTFLIGHT_FILE.write_text(f"{{\n{lines}\n}}\n")
    for clip_id, report in reports.items():
        if report["status"] != "pass":
            print(clip_id, report["status"], [r["label"] for r in report["regions"]])
    print(f"{len(reports)} clips in {findings.POSTFLIGHT_FILE.name}")
