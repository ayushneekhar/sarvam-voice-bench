#!/usr/bin/env python3
"""Build a 100% self-contained, power-cut-proof static mirror of Sarvam Voice Lab.

Zero external Python dependencies (stdlib only). Produces `dist-static/` ready for
one-command deployment to Cloudflare Pages (`wrangler pages deploy dist-static`) or
GitHub Pages, serving every saved finding, WAV clip, model comparison, repeat study,
Ear Test, demo video, and client-side Preflight Shield with zero backend required.

Usage:
    python3 scripts/build_static_mirror.py
    python3 scripts/build_static_mirror.py --output /tmp/test-static-mirror
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import types
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
HEX32_RE = re.compile(r"^[0-9a-f]{32}$")
CLIP_URL_RE = re.compile(r"/api/clips/([0-9a-f]{32})\.wav$")
HTML_ASSET_RE = re.compile(r"""(?:src|href)=["'](/[^"'#?]+)["']""")

VIDEO_NAMES = ("demo-v3.mp4", "checkpoint3.mp4")
CF_PAGES_MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MiB per-file limit on Cloudflare Pages

# Public-facing headers for Cloudflare Pages. Explicit routes prevent duplicate
# Content-Type headers when mixing JSON and Markdown under /api/findings/.
CLOUDFLARE_HEADERS = """\
# Static API JSON endpoints (extensionless + .json)
/api/health
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=300
  Access-Control-Allow-Origin: *

/api/catalog
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/benchmarks
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=300

/api/findings
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings.json
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/index.json
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/bugs
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/matrix
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/languages
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/comparison
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/repeats
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/findings/export.md
  Content-Type: text/markdown; charset=utf-8
  Content-Disposition: attachment; filename="sarvam-voice-lab-bugs.md"
  Cache-Control: public, max-age=3600

/api/shield/examples
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/voice-agent/seeded
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/cowork/manifest
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/cowork/audit
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=300

/api/cowork/openapi.json
  Content-Type: application/json; charset=utf-8
  Cache-Control: public, max-age=3600

/api/cowork/skill
  Content-Type: text/markdown; charset=utf-8
  Cache-Control: public, max-age=3600

/api/cowork/knowledge
  Content-Type: text/markdown; charset=utf-8
  Cache-Control: public, max-age=3600

# Saved audio and video assets
/api/clips/*
  Content-Type: audio/wav
  Cache-Control: public, max-age=86400, immutable

/evidence/*
  Content-Type: audio/mpeg
  Cache-Control: public, max-age=86400, immutable

/*.mp4
  Content-Type: video/mp4
  Cache-Control: public, max-age=3600
"""

CLOUDFLARE_REDIRECTS = """\
# Directory-backed aggregate findings endpoint (200 internal rewrite, no URL change)
/api/findings   /api/findings/index.json  200
/api/findings/  /api/findings/index.json  200
"""


def _detect_main_worktree(repo_root: Path) -> Path | None:
    """If running in a git worktree, return the parent checkout root for gitignored assets."""
    dot_git = repo_root / ".git"
    if not dot_git.is_file():
        return None
    raw = dot_git.read_text(encoding="utf-8", errors="ignore").strip()
    if not raw.startswith("gitdir:"):
        return None
    gitdir = Path(raw.split(":", 1)[1].strip())
    if not gitdir.is_absolute():
        gitdir = (repo_root / gitdir).resolve()
    # Standard worktree layout: <main-repo>/.git/worktrees/<worktree-name>
    if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
        candidate = gitdir.parent.parent.parent
        if candidate.is_dir():
            return candidate
    return None


def _resolve_asset_path(
    explicit: Path | None,
    rel: str,
    repo_root: Path,
    assets_root: Path | None,
) -> Path:
    if explicit is not None:
        return explicit.resolve()
    primary = repo_root / rel
    if primary.exists():
        return primary
    if assets_root is not None:
        fallback = assets_root / rel
        if fallback.exists():
            return fallback
    return primary


def _ensure_stdlib_backend_imports(backend_dir: Path) -> None:
    """Import pure-stdlib backend modules without requiring a virtualenv or python-dotenv."""
    if "dotenv" not in sys.modules:
        try:
            import dotenv  # noqa: F401
        except ImportError:
            stub = types.ModuleType("dotenv")
            stub.dotenv_values = lambda *args, **kwargs: {}  # type: ignore[attr-defined]
            sys.modules["dotenv"] = stub
    backend_str = str(backend_dir.resolve())
    if backend_str not in sys.path:
        sys.path.insert(0, backend_str)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _extract_hex_ids(obj: Any, found: set[str]) -> None:
    """Recursively collect 32-hex clip/run IDs from structured evidence JSON."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if isinstance(value, str):
                if key in ("clip_id", "run_id", "id") and HEX32_RE.fullmatch(value):
                    found.add(value)
                elif key in ("clip_file", "audio_url"):
                    m = re.search(r"([0-9a-f]{32})\.wav$", value)
                    if m:
                        found.add(m.group(1))
            else:
                _extract_hex_ids(value, found)
    elif isinstance(obj, list):
        for item in obj:
            _extract_hex_ids(item, found)


def _load_public_db_runs(bench_db: Path) -> tuple[list[dict[str, Any]], set[str]]:
    """Read public benchmark/probe/community runs and private dub IDs (excluded from mirror)."""
    if not bench_db.is_file():
        return [], set()
    dub_ids: set[str] = set()
    runs: list[dict[str, Any]] = []
    con = sqlite3.connect(f"file:{bench_db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "dubs" in tables:
            dub_ids = {r[0] for r in con.execute("SELECT id FROM dubs") if isinstance(r[0], str)}
        if "runs" in tables:
            for row in con.execute("SELECT * FROM runs ORDER BY created_at DESC, rowid DESC"):
                rid = row["id"]
                if rid in dub_ids:
                    continue
                adjusted = row["adjusted_wer"]
                runs.append(
                    {
                        **dict(row),
                        "adjusted_wer": row["wer"] if adjusted is None else adjusted,
                        "tag_leak_detected": bool(row["tag_leak_detected"]),
                        "leaked_tags": json.loads(row["leaked_tags"]),
                        "warnings": json.loads(row["warnings"]),
                        "audio_url": f"/api/clips/{rid}.wav",
                    }
                )
    finally:
        con.close()
    return runs, dub_ids


def _enrich_clip_urls(obj: Any, copied_clips: set[str]) -> Any:
    """Attach `/api/clips/{clip_id}.wav` on evidence entries whose clip exists in the mirror."""
    if isinstance(obj, dict):
        enriched = {k: _enrich_clip_urls(v, copied_clips) for k, v in obj.items()}
        for id_key in ("clip_id", "run_id"):
            cid = enriched.get(id_key)
            if isinstance(cid, str) and cid in copied_clips and not enriched.get("audio_url"):
                enriched["audio_url"] = f"/api/clips/{cid}.wav"
        return enriched
    if isinstance(obj, list):
        return [_enrich_clip_urls(item, copied_clips) for item in obj]
    return obj


def _fallback_mp3_url(probe_id: str | None, out_dir: Path) -> str | None:
    if not probe_id:
        return None
    if (out_dir / "evidence" / f"{probe_id}.mp3").is_file():
        return f"/evidence/{probe_id}.mp3"
    return None


def _patch_missing_audio_urls(
    bugs_data: dict[str, Any],
    matrix_data: dict[str, Any],
    examples_data: dict[str, Any],
    seeded_data: dict[str, Any],
    repeats_data: dict[str, Any] | None,
    out_dir: Path,
) -> None:
    """When WAV clips are unavailable (e.g. fresh git clone), fall back to bundled MP3s."""
    for bug in bugs_data.get("bugs", []):
        if not bug.get("audio_url"):
            bug["audio_url"] = _fallback_mp3_url(bug.get("main_probe_id"), out_dir)
        for clip in bug.get("evidence_clips", []):
            if not clip.get("audio_url"):
                clip["audio_url"] = _fallback_mp3_url(clip.get("probe_id"), out_dir)
    for cat in matrix_data.get("categories", []):
        for run in cat.get("runs", []):
            if not run.get("audio_url"):
                run["audio_url"] = _fallback_mp3_url(run.get("probe_id"), out_dir)
    for ex in examples_data.get("examples", []):
        before, after = ex.get("before", {}), ex.get("after", {})
        if not after.get("audio_url"):
            after["audio_url"] = _fallback_mp3_url(ex.get("id"), out_dir)
        if not before.get("audio_url"):
            # Map shield example IDs to their before-probe MP3 if bundled
            before_map = {
                "shield-markdown": "markdown-en",
                "shield-closing-tag": "closing-laugh-en",
                "shield-unsupported-tags": "en-leak-probe",
                "shield-ssml-break": "external-tag-ssml",
            }
            before["audio_url"] = _fallback_mp3_url(before_map.get(ex.get("id", "")), out_dir)
    for idx, turn in enumerate(seeded_data.get("turns", []), start=1):
        if not turn.get("audio_url"):
            turn["audio_url"] = _fallback_mp3_url(f"support-{idx}", out_dir)
    if isinstance(repeats_data, dict):
        for variant, clip in (repeats_data.get("bug12_clips") or {}).items():
            url = clip.get("audio_url")
            if isinstance(url, str) and not (out_dir / url.lstrip("/")).is_file():
                clip["audio_url"] = _fallback_mp3_url(f"bug12-{variant}", out_dir)


def _build_static_cowork_audit(matrix_data: dict[str, Any], public_url: str) -> dict[str, Any]:
    """Pure-stdlib static equivalent of POST /api/cowork/audit for offline/Pages mirrors."""
    runs = [run for cat in matrix_data["categories"] for run in cat["runs"]]
    by_probe = {run["probe_id"]: run for run in runs}
    baseline = next(c for c in matrix_data["categories"] if c["id"] == "language_baseline")
    by_tag: dict[str, int] = {}
    for run in runs:
        for tag in run.get("tag_leaks", []):
            by_tag[tag] = by_tag.get(tag, 0) + 1
    high = [f for f in matrix_data["findings"] if f["severity"] == "high"]
    severities = [f["severity"] for f in matrix_data["findings"]]
    checks = []
    for finding in high:
        for probe_id in finding.get("live_probes", finding["probes"]):
            run = by_probe[probe_id]
            audio = run.get("audio_url")
            checks.append(
                {
                    "probe_id": probe_id,
                    "bug_number": finding["number"],
                    "script": run["script"],
                    "language_code": run["language_code"],
                    "speaker": run["speaker"],
                    "last_transcript": run["transcript"],
                    "last_leaks": run["tag_leaks"],
                    "clip_url": public_url + audio if audio else None,
                    "pass_when": "No tag is heard in the transcript, or `warnings` names every ignored tag.",
                }
            )
    runs_with_leaks = matrix_data["totals"]["runs_with_leaks"]
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "evidence_date": max(run["created_at"] for run in runs)[:10],
        "verdict": "attention" if high else "healthy",
        "headline": (
            f"{len(high)} open high-severity bugs. {runs_with_leaks} of {len(runs)} saved runs "
            f"read a tag out loud. The {baseline['summary']['runs']}-language baseline averages "
            f"{baseline['summary']['avg_wer']:.1%} WER."
        ),
        "live_calls_configured": False,
        "baseline": {
            "languages": len({run["language_code"] for run in baseline["runs"]}),
            "avg_wer": baseline["summary"]["avg_wer"],
            "runs_with_leaks": baseline["summary"]["runs_with_leaks"],
        },
        "tag_leaks": {
            "runs_checked": len(runs),
            "runs_with_leaks": runs_with_leaks,
            "tags_leaked": sum(by_tag.values()),
            "by_tag": by_tag,
        },
        "recent": {"hours": 24, "runs": 0, "runs_with_leaks": 0, "leaking_run_ids": []},
        "open_high_severity_bugs": [
            {
                key: finding[key]
                for key in ("number", "severity", "product", "title", "expected", "actual", "workaround", "request_ids")
            }
            for finding in high
        ],
        "open_bugs_by_severity": {s: severities.count(s) for s in ("high", "medium", "low")},
        "recommended_checks": checks,
        "live_check": None,
    }


def _read_env_secrets(repo_root: Path, assets_root: Path | None) -> tuple[list[str], list[str]]:
    """Read secret literals from gitignored .env.local purely for local NDA leak verification."""
    keys: list[str] = []
    model_parts: list[str] = []
    for base in filter(None, (repo_root, assets_root)):
        env_path = base / ".env.local"
        if not env_path.is_file():
            continue
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if not v:
                continue
            if k in ("SARVAM_API_KEY", "SARVAM_VOICE_AGENT_API_KEY") and v not in keys:
                keys.append(v)
            elif k == "SARVAM_TTS_MODEL" and not model_parts:
                model_parts = re.findall(r"[a-z0-9]+", v.lower())
        if keys or model_parts:
            break
    return keys, model_parts


def verify_mirror(
    out_dir: Path,
    repo_root: Path,
    assets_root: Path | None,
) -> tuple[list[str], list[str]]:
    """Validate JSON syntax, referenced asset links, file sizes, and NDA zero-leak."""
    errors: list[str] = []
    warnings: list[str] = []

    required_files = [
        "index.html",
        "_headers",
        "_redirects",
        ".nojekyll",
        "api/health",
        "api/catalog",
        "api/benchmarks",
        "api/findings/index.json",
        "api/findings.json",
        "api/findings/bugs",
        "api/findings/matrix",
        "api/findings/languages",
        "api/findings/comparison",
        "api/findings/export.md",
        "api/shield/examples",
        "api/voice-agent/seeded",
        "api/cowork/audit",
    ]
    for rel in required_files:
        if not (out_dir / rel).is_file():
            errors.append(f"Missing required mirror file: {rel}")

    json_endpoints = [
        "api/health",
        "api/catalog",
        "api/benchmarks",
        "api/findings/index.json",
        "api/findings.json",
        "api/findings/bugs",
        "api/findings/matrix",
        "api/findings/languages",
        "api/findings/comparison",
        "api/shield/examples",
        "api/voice-agent/seeded",
        "api/cowork/audit",
    ]
    if (out_dir / "api/findings/repeats").is_file():
        json_endpoints.append("api/findings/repeats")

    referenced_urls: set[str] = set()

    def collect_urls(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k.endswith("audio_url") and isinstance(v, str) and v.startswith("/"):
                    referenced_urls.add(v)
                else:
                    collect_urls(v)
        elif isinstance(node, list):
            for item in node:
                collect_urls(item)

    for rel in json_endpoints:
        path = out_dir / rel
        if not path.is_file():
            continue
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
            collect_urls(parsed)
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {rel}: {exc}")

    for url in sorted(referenced_urls):
        target = out_dir / url.lstrip("/")
        if not target.is_file():
            errors.append(f"Broken static audio link: {url}")

    index_html = out_dir / "index.html"
    if index_html.is_file():
        for asset_url in sorted(set(HTML_ASSET_RE.findall(index_html.read_text(encoding="utf-8")))):
            if asset_url.startswith("/api/"):
                continue
            if not (out_dir / asset_url.lstrip("/")).exists():
                errors.append(f"Missing asset referenced by index.html: {asset_url}")

    # Check Cloudflare Pages per-file 25 MiB limit (advisory warning)
    for path in sorted(out_dir.rglob("*")):
        if path.is_file() and path.stat().st_size > CF_PAGES_MAX_FILE_BYTES:
            size_mb = path.stat().st_size / (1024 * 1024)
            rel = path.relative_to(out_dir)
            warnings.append(
                f"{rel} is {size_mb:.1f} MiB (>25 MiB Cloudflare Pages single-file limit; "
                "OK for GitHub Pages, or pass --max-video-mb 24 for Cloudflare Pages)."
            )

    # NDA / secret zero-leak scan across all generated text/JSON/HTML/JS/CSS files
    keys, model_parts = _read_env_secrets(repo_root, assets_root)
    model_re = re.compile(r"[\W_]*".join(map(re.escape, model_parts)), re.I) if model_parts else None
    text_suffixes = {"", ".json", ".md", ".html", ".js", ".css", ".svg", ".txt", ".webmanifest"}
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        if path.name in (".nojekyll",):
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        rel = str(path.relative_to(out_dir))
        if any(key in content for key in keys):
            errors.append(f"Secret key leak detected in {rel}")
        if model_re and model_re.search(rel + "\n" + content):
            errors.append(f"Unreleased model ID leak detected in {rel}")

    return errors, warnings


def build_static_mirror(
    *,
    repo_root: Path = REPO_ROOT,
    output_dir: Path | None = None,
    frontend_dist: Path | None = None,
    clips_dir: Path | None = None,
    static_dir: Path | None = None,
    bench_db: Path | None = None,
    assets_root: Path | None = None,
    use_worktree_fallback: bool = True,
    max_video_mb: float | None = None,
    verify: bool = True,
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    out_dir = (output_dir or (repo_root / "dist-static")).resolve()
    if out_dir in (Path("/"), repo_root, repo_root.parent):
        raise ValueError(f"Refusing to overwrite unsafe output directory: {out_dir}")

    fallback_root = assets_root.resolve() if assets_root else (
        _detect_main_worktree(repo_root) if use_worktree_fallback else None
    )

    src_frontend = _resolve_asset_path(frontend_dist, "frontend/dist", repo_root, fallback_root)
    src_clips = _resolve_asset_path(clips_dir, "backend/data/clips", repo_root, fallback_root)
    src_static = _resolve_asset_path(static_dir, "backend/static", repo_root, fallback_root)
    src_bench_db = _resolve_asset_path(bench_db, "backend/data/bench.db", repo_root, fallback_root)

    if not src_frontend.is_dir() or not (src_frontend / "index.html").is_file():
        raise FileNotFoundError(
            f"Built frontend not found at {src_frontend}. "
            "Run `(cd frontend && npm ci && npm run build)` or pass --frontend-dist."
        )

    backend_dir = repo_root / "backend"
    _ensure_stdlib_backend_imports(backend_dir)

    from app import catalog, config, findings, showcase, store  # type: ignore[import-not-found]

    # Point backend clip lookup directly at resolved src_clips (works for any --clips-dir name).
    def _mirror_clip_path(clip_id: str) -> Path | None:
        if not HEX32_RE.fullmatch(clip_id) or not src_clips.is_dir():
            return None
        candidate = src_clips / f"{clip_id}.wav"
        return candidate if candidate.is_file() else None

    config.DATA_DIR = src_clips.parent if src_clips.is_dir() else (backend_dir / "data")
    store.clip_path = _mirror_clip_path  # type: ignore[assignment]
    for cached_fn in (findings._postflight, findings._rows, findings._findings, showcase._load):
        cached_fn.cache_clear()

    # 1. Fresh output directory seeded with frontend/dist/*
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(src_frontend, out_dir)

    # 2. Collect ALL public saved WAV clip IDs (never private visitor dubs!)
    public_runs, dub_ids = _load_public_db_runs(src_bench_db)
    public_clip_ids: set[str] = set(findings.evidence_clip_ids())
    for ev_file in sorted((backend_dir / "app").glob("evidence_*.json")):
        _extract_hex_ids(json.loads(ev_file.read_text(encoding="utf-8")), public_clip_ids)
    for run in public_runs:
        if HEX32_RE.fullmatch(run["id"]):
            public_clip_ids.add(run["id"])
    public_clip_ids -= dub_ids

    copied_clips: set[str] = set()
    missing_clips: list[str] = []
    if src_clips.is_dir():
        clips_out = out_dir / "api" / "clips"
        clips_out.mkdir(parents=True, exist_ok=True)
        for clip_id in sorted(public_clip_ids):
            src_wav = src_clips / f"{clip_id}.wav"
            if src_wav.is_file():
                shutil.copy2(src_wav, clips_out / f"{clip_id}.wav")
                copied_clips.add(clip_id)
            else:
                missing_clips.append(clip_id)

    for variant in ("before", "after", "words"):
        name = f"bug12-{variant}.wav"
        if (src_static / name).is_file():
            shutil.copy2(src_static / name, out_dir / name)

    # 3. Copy demo videos if present
    copied_videos: list[str] = []
    skipped_videos: list[str] = []
    for name in VIDEO_NAMES:
        src_vid = src_static / name
        if not src_vid.is_file():
            continue
        size_mb = src_vid.stat().st_size / (1024 * 1024)
        if max_video_mb is not None and size_mb > max_video_mb:
            skipped_videos.append(f"{name} ({size_mb:.1f} MiB > --max-video-mb {max_video_mb})")
            continue
        shutil.copy2(src_vid, out_dir / name)
        copied_videos.append(name)

    # 4. Generate static JSON & Markdown API endpoints
    bugs_data = findings.bugs()
    matrix_data = findings.matrix()
    languages_data = findings.languages()
    dossier_md = findings.dossier()
    examples_data = showcase.shield_examples()
    seeded_data = showcase.seeded_conversation()

    comparison_path = backend_dir / "app" / "evidence_comparison.json"
    comparison_raw = json.loads(comparison_path.read_text(encoding="utf-8")) if comparison_path.is_file() else {}
    comparison_data = _enrich_clip_urls(comparison_raw, copied_clips)

    repeats_path = backend_dir / "app" / "evidence_repeats.json"
    repeats_data: Any = None
    if repeats_path.is_file():
        repeats_data = _enrich_clip_urls(
            json.loads(repeats_path.read_text(encoding="utf-8")), copied_clips
        )

    _patch_missing_audio_urls(
        bugs_data, matrix_data, examples_data, seeded_data, repeats_data, out_dir
    )

    # Public benchmarks snapshot (filter audio_url to clips actually present in the mirror)
    mirror_runs = [
        {**run, "audio_url": f"/api/clips/{run['id']}.wav" if run["id"] in copied_clips else None}
        for run in public_runs
    ]
    benchmarks_data = {"runs": mirror_runs, **store.overview(mirror_runs)}
    if benchmarks_data.get("featured_leak_run"):
        fid = benchmarks_data["featured_leak_run"]["id"]
        if fid not in copied_clips:
            benchmarks_data["featured_leak_run"]["audio_url"] = None

    health_data = {
        "ok": True,
        "model_configured": False,
        "api_key_configured": False,
        "static_mirror": True,
        "built_at": datetime.now(UTC).isoformat(),
    }

    aggregate_findings: dict[str, Any] = {
        "static_mirror": True,
        "summary": bugs_data["summary"],
        "hero_bug_ids": bugs_data["hero_bug_ids"],
        "bugs": bugs_data["bugs"],
        "languages": languages_data["languages"],
        "matrix": matrix_data,
        "comparison": comparison_data,
    }
    if repeats_data is not None:
        aggregate_findings["repeats"] = repeats_data

    api_dir = out_dir / "api"
    _write_json(api_dir / "health", health_data)
    _write_json(api_dir / "catalog", catalog.CATALOG)
    _write_json(api_dir / "benchmarks", benchmarks_data)
    _write_json(api_dir / "findings" / "index.json", aggregate_findings)
    _write_json(api_dir / "findings.json", aggregate_findings)
    _write_json(api_dir / "findings" / "bugs", bugs_data)
    _write_json(api_dir / "findings" / "matrix", matrix_data)
    _write_json(api_dir / "findings" / "languages", languages_data)
    _write_json(
        api_dir / "findings" / "comparison",
        {"comparison": comparison_data, "repeats": repeats_data},
    )
    if repeats_data is not None:
        _write_json(api_dir / "findings" / "repeats", repeats_data)
    _write_text(api_dir / "findings" / "export.md", dossier_md)
    _write_json(api_dir / "shield" / "examples", examples_data)
    _write_json(api_dir / "voice-agent" / "seeded", seeded_data)

    # Cowork static artifacts (so Products -> Download SKILL.md / FINDINGS.md & Run Audit work offline too)
    cowork_dir = repo_root / "cowork"
    cowork_out = api_dir / "cowork"
    cowork_out.mkdir(parents=True, exist_ok=True)
    if (cowork_dir / "openapi.json").is_file():
        shutil.copy2(cowork_dir / "openapi.json", cowork_out / "openapi.json")
    if (cowork_dir / "SKILL.md").is_file():
        shutil.copy2(cowork_dir / "SKILL.md", cowork_out / "skill")
    if (repo_root / "FINDINGS.md").is_file():
        shutil.copy2(repo_root / "FINDINGS.md", cowork_out / "knowledge")
    _write_json(cowork_out / "audit", _build_static_cowork_audit(matrix_data, config.PUBLIC_URL))
    _write_json(
        cowork_out / "manifest",
        {
            "name": "Sarvam Voice Lab",
            "static_mirror": True,
            "homepage": config.PUBLIC_URL,
            "skill_url": "/api/cowork/skill",
            "knowledge_url": "/api/cowork/knowledge",
            "openapi_url": "/api/cowork/openapi.json",
        },
    )

    # 5. Cloudflare Pages & GitHub Pages deployment glue
    _write_text(out_dir / "_headers", CLOUDFLARE_HEADERS)
    _write_text(out_dir / "_redirects", CLOUDFLARE_REDIRECTS)
    _write_text(out_dir / ".nojekyll", "")

    # 6. Collect stats & run post-build verification
    all_files = [p for p in out_dir.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in all_files)
    summary: dict[str, Any] = {
        "output_dir": str(out_dir),
        "sources": {
            "frontend_dist": str(src_frontend),
            "clips_dir": str(src_clips) if src_clips.is_dir() else None,
            "static_dir": str(src_static) if src_static.is_dir() else None,
            "bench_db": str(src_bench_db) if src_bench_db.is_file() else None,
        },
        "file_count": len(all_files),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "copied_wav_clips": len(copied_clips),
        "excluded_private_dubs": len(dub_ids),
        "missing_wav_clips": len(missing_clips),
        "copied_videos": copied_videos,
        "skipped_videos": skipped_videos,
        "repeats_included": repeats_data is not None,
    }

    if verify:
        errors, warnings = verify_mirror(out_dir, repo_root, fallback_root)
        summary["verification_errors"] = errors
        summary["verification_warnings"] = warnings
        if errors:
            raise RuntimeError("Static mirror verification failed:\n  - " + "\n  - ".join(errors))

    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a zero-backend static mirror of Sarvam Voice Lab for Cloudflare/GitHub Pages."
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=REPO_ROOT / "dist-static",
        help="Output directory (default: dist-static/)",
    )
    parser.add_argument("--frontend-dist", type=Path, default=None, help="Path to built frontend/dist")
    parser.add_argument("--clips-dir", type=Path, default=None, help="Path to backend/data/clips")
    parser.add_argument("--static-dir", type=Path, default=None, help="Path to backend/static videos")
    parser.add_argument("--bench-db", type=Path, default=None, help="Path to backend/data/bench.db")
    parser.add_argument(
        "--assets-root",
        type=Path,
        default=None,
        help="Optional fallback checkout root for gitignored build/media assets",
    )
    parser.add_argument(
        "--no-worktree-fallback",
        action="store_true",
        help="Do not fall back to the parent git worktree for missing gitignored assets",
    )
    parser.add_argument(
        "--max-video-mb",
        type=float,
        default=None,
        help="Skip videos larger than this size in MiB (e.g. 24 for strict Cloudflare Pages 25 MiB cap)",
    )
    parser.add_argument("--no-verify", action="store_true", help="Skip post-build integrity verification")
    args = parser.parse_args(argv)

    summary = build_static_mirror(
        output_dir=args.output,
        frontend_dist=args.frontend_dist,
        clips_dir=args.clips_dir,
        static_dir=args.static_dir,
        bench_db=args.bench_db,
        assets_root=args.assets_root,
        use_worktree_fallback=not args.no_worktree_fallback,
        max_video_mb=args.max_video_mb,
        verify=not args.no_verify,
    )

    print(f"Static mirror built at: {summary['output_dir']}")
    print(f"  Files:        {summary['file_count']} ({summary['total_mb']:.2f} MiB)")
    print(f"  WAV clips:    {summary['copied_wav_clips']} public copied "
          f"(excluded {summary['excluded_private_dubs']} private dubs, "
          f"{summary['missing_wav_clips']} missing)")
    print(f"  Videos:       {', '.join(summary['copied_videos']) or 'none'}")
    if summary["skipped_videos"]:
        print(f"  Skipped vids: {', '.join(summary['skipped_videos'])}")
    print(f"  50x repeats:  {'included' if summary['repeats_included'] else 'not yet present'}")
    for warn in summary.get("verification_warnings", []):
        print(f"  [WARN] {warn}")
    if not args.no_verify:
        print("  Verification: PASS (all JSON valid, zero broken asset links, NDA zero-leak verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
