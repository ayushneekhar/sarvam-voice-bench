"""Sarvam Cowork integration: the voice QA audit, and the connector that serves it.

A Cowork agent reaches this app in one of two ways. A custom connector is a remote MCP
server that Cowork is given by URL; `mcp()` is that server. An agent with a Custom API calls
the same audit over plain HTTP, as cowork/openapi.json describes it.

The audit reads saved evidence and the local run history, so a daily schedule costs nothing.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel, Field

from . import config, findings, store

PREFIX = "/api/cowork"
CONNECTOR_NAME = "Sarvam Voice Lab"
MCP_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")  # newest first
SCHEDULE = {
    "name": "Daily voice QA audit",
    "cron": "0 9 * * *",
    "timezone": "Asia/Kolkata",
    "prompt": "Run the voice QA audit with the sarvam-voice-qa skill. Report the verdict, any new "
    "tag leaks from the last 24 hours, and the open high-severity bugs. Draft a bug report for "
    "every bug that is new since the last run.",
}
_RECENT_HOURS = 24


def _regression_probes() -> list[str]:
    """The probes behind the high-severity bugs. These are the ones worth running again."""
    return [p for f in findings.FINDINGS if f["severity"] == "high" for p in _live_probes(f)]


def _live_probes(finding: dict) -> list[str]:
    """Those whose bug a live check can see: it looks for spoken tags."""
    return finding.get("live_probes", finding["probes"])


class AuditRequest(BaseModel):
    live: bool = Field(
        default=False,
        description="Also run one regression probe against the live voice. This uses paid credits, "
        "counts towards the shared rate limits, and saves a public run.",
    )
    probe_id: Literal[tuple(_regression_probes())] = Field(
        default="closing-laugh-en", description="The probe to run when `live` is true."
    )


class Baseline(BaseModel):
    languages: int
    avg_wer: float = Field(description="Word error rate as a fraction: 0.033 is 3.3%.")
    runs_with_leaks: int


class TagLeaks(BaseModel):
    runs_checked: int
    runs_with_leaks: int
    tags_leaked: int
    by_tag: dict[str, int]


class RecentRuns(BaseModel):
    hours: int
    runs: int
    runs_with_leaks: int
    leaking_run_ids: list[str] = Field(description="The newest ones, five at most.")


class Bug(BaseModel):
    number: int
    severity: Literal["high", "medium", "low"]
    product: str
    title: str
    expected: str
    actual: str
    workaround: str
    request_ids: list[str]


class RegressionCheck(BaseModel):
    probe_id: str
    bug_number: int
    script: str
    language_code: str
    speaker: str
    last_transcript: str
    last_leaks: list[str]
    clip_url: str | None
    pass_when: str


class LiveCheck(BaseModel):
    probe_id: str
    run_id: str
    transcript: str
    wer: float
    tag_leaks: list[str]
    warnings: list[str]
    request_id: str | None
    clip_url: str
    bug_reproduced: bool


class Audit(BaseModel):
    generated_at: str
    evidence_date: str = Field(description="When the newest saved probe was recorded.")
    verdict: Literal["healthy", "attention"]
    headline: str
    live_calls_configured: bool
    baseline: Baseline
    tag_leaks: TagLeaks = Field(description="Over the baseline and every stress probe.")
    recent: RecentRuns = Field(description="Runs saved on the public bench, by anyone.")
    open_high_severity_bugs: list[Bug]
    open_bugs_by_severity: dict[str, int]
    recommended_checks: list[RegressionCheck]
    live_check: LiveCheck | None = None


def _recent() -> RecentRuns:
    # Visitors write their own scripts, so an agent gets counts and IDs, never their text.
    since = (datetime.now(UTC) - timedelta(hours=_RECENT_HOURS)).isoformat()
    runs = [run for run in store.list_runs() if run["created_at"] >= since]
    leaking = [run["id"] for run in runs if run["tag_leak_detected"]]
    return RecentRuns(
        hours=_RECENT_HOURS,
        runs=len(runs),
        runs_with_leaks=len(leaking),
        leaking_run_ids=leaking[:5],
    )


def _clip_url(path: str | None) -> str | None:
    return config.PUBLIC_URL + path if path else None


def audit() -> Audit:
    """The state of the bench from saved evidence. Calls nothing that costs money."""
    data = findings.matrix()
    runs = [run for category in data["categories"] for run in category["runs"]]
    by_probe = {run["probe_id"]: run for run in runs}
    baseline = next(c for c in data["categories"] if c["id"] == "language_baseline")

    by_tag: dict[str, int] = {}
    for run in runs:
        for tag in run["tag_leaks"]:
            by_tag[tag] = by_tag.get(tag, 0) + 1
    leaks = TagLeaks(
        runs_checked=len(runs),
        runs_with_leaks=data["totals"]["runs_with_leaks"],
        tags_leaked=sum(by_tag.values()),
        by_tag=by_tag,
    )

    high = [f for f in data["findings"] if f["severity"] == "high"]
    severities = [f["severity"] for f in data["findings"]]
    checks = [
        RegressionCheck(
            probe_id=probe,
            bug_number=finding["number"],
            script=run["script"],
            language_code=run["language_code"],
            speaker=run["speaker"],
            last_transcript=run["transcript"],
            last_leaks=run["tag_leaks"],
            clip_url=_clip_url(run["audio_url"]),
            pass_when="No tag is heard in the transcript, or `warnings` names every ignored tag.",
        )
        for finding in high
        for probe in _live_probes(finding)
        for run in [by_probe[probe]]
    ]
    return Audit(
        generated_at=datetime.now(UTC).isoformat(),
        evidence_date=max(run["created_at"] for run in runs)[:10],
        verdict="attention" if high else "healthy",
        headline=f"{len(high)} open high-severity bugs. {leaks.runs_with_leaks} of "
        f"{leaks.runs_checked} saved runs read a tag out loud. The "
        f"{baseline['summary']['runs']}-language baseline averages "
        f"{baseline['summary']['avg_wer']:.1%} WER.",
        live_calls_configured=config.get_settings().live_configured,
        baseline=Baseline(
            languages=len({run["language_code"] for run in baseline["runs"]}),
            avg_wer=baseline["summary"]["avg_wer"],
            runs_with_leaks=baseline["summary"]["runs_with_leaks"],
        ),
        tag_leaks=leaks,
        recent=_recent(),
        open_high_severity_bugs=[Bug(**finding) for finding in high],
        open_bugs_by_severity={s: severities.count(s) for s in ("high", "medium", "low")},
        recommended_checks=checks,
    )


def live_check(probe_id: str, run: dict) -> LiveCheck:
    return LiveCheck(
        probe_id=probe_id,
        run_id=run["id"],
        transcript=run["asr_transcript"],
        wer=run["wer"],
        tag_leaks=run["leaked_tags"],
        warnings=run["warnings"],
        request_id=run["request_id"],
        clip_url=_clip_url(run["audio_url"]),
        bug_reproduced=bool(run["leaked_tags"]),
    )


def skill() -> str:
    return (config.COWORK_DIR / "SKILL.md").read_text()


def knowledge() -> str:
    return config.FINDINGS_FILE.read_text()


def manifest() -> dict:
    base = config.PUBLIC_URL + PREFIX
    return {
        "name": CONNECTOR_NAME,
        "description": "Voice QA for Sarvam's speech models: benchmark health, tag leaks and "
        "reproducible bug reports.",
        "version": "1.0.0",
        "homepage": config.PUBLIC_URL,
        "connector": {
            "url": f"{base}/mcp",
            "transport": "streamable-http",
            "auth": "none",
            "tools": [{key: tool[key] for key in ("name", "description")} for tool in TOOLS],
        },
        "custom_api": {
            "host": config.PUBLIC_URL.removeprefix("https://"),
            "openapi_url": f"{base}/openapi.json",
            "auth": "none",
        },
        "skill_url": f"{base}/skill",
        "knowledge_url": f"{base}/knowledge",
        "endpoints": {
            "manifest": f"GET {base}/manifest",
            "skill": f"GET {base}/skill",
            "openapi": f"GET {base}/openapi.json",
            "knowledge": f"GET {base}/knowledge",
            "audit": f"POST {base}/audit",
            "mcp": f"POST {base}/mcp",
        },
        "scheduled_audit": SCHEDULE,
        "setup": [
            "Connectors: add a custom connector with connector.url and no sign-in.",
            "Skills: upload the file from skill_url.",
            "Knowledge Bases: upload the file from knowledge_url.",
            "Agent: attach the connector, the skill and the knowledge base.",
            "Scheduled Tasks: point scheduled_audit at the agent.",
        ],
    }


def openapi(app: FastAPI) -> dict:
    """What cowork/openapi.json holds. scripts/export_openapi.py writes it."""
    routes = [route for route in app.routes if getattr(route, "path", "").startswith(PREFIX)]
    return get_openapi(
        title=CONNECTOR_NAME,
        version="1.0.0",
        openapi_version="3.1.0",
        description="Voice QA audits for Sarvam's speech models. No sign-in is needed.",
        routes=routes,
        servers=[{"url": config.PUBLIC_URL}],
    )


# --- MCP ----------------------------------------------------------------------
# Streamable HTTP without sessions: every POST carries one JSON-RPC message and gets a JSON
# answer. Both tools only read, so an unattended agent can never spend credits here.

_NO_INPUT = {"type": "object", "properties": {}, "additionalProperties": False}
_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
TOOLS = [
    {
        "name": "run_voice_qa_audit",
        "title": "Run voice QA audit",
        "description": "Current benchmark health, open high-severity bugs with request IDs, "
        "tag-leak counts and recommended regression checks. Free: it uses saved evidence.",
        "inputSchema": _NO_INPUT,
        "outputSchema": Audit.model_json_schema(),
        "annotations": _READ_ONLY,
    },
    {
        "name": "read_findings",
        "title": "Read the findings report",
        "description": "The full FINDINGS.md report in Markdown, with reproduction steps, evidence "
        "tables and suggested fixes for every bug.",
        "inputSchema": _NO_INPUT,
        "annotations": _READ_ONLY,
    },
]


def _call_tool(name: object) -> dict | None:
    if name == "run_voice_qa_audit":
        result = audit().model_dump()
        text = json.dumps(result, ensure_ascii=False)
        return {"content": [{"type": "text", "text": text}], "structuredContent": result}
    if name == "read_findings":
        return {"content": [{"type": "text", "text": knowledge()}]}
    return None


def mcp(message: object) -> dict | None:
    """Answer one JSON-RPC message. None means that there is nothing to answer."""

    def error(code: int, text: str) -> dict:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": text}}

    request_id = message.get("id") if isinstance(message, dict) else None
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return error(-32600, "Send one JSON-RPC 2.0 message.")
    method = message.get("method")
    if "id" not in message or method is None:
        return None  # a notification, or an answer to a request this server never makes
    params = message.get("params")
    params = params if isinstance(params, dict) else {}

    if method == "initialize":
        wanted = params.get("protocolVersion")
        result = {
            "protocolVersion": wanted if wanted in MCP_VERSIONS else MCP_VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "sarvam-voice-lab", "title": CONNECTOR_NAME, "version": "1.0.0"},
            "instructions": "Run run_voice_qa_audit first. Read read_findings for the details and "
            "reproduction steps of a bug.",
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = _call_tool(params.get("name"))
        if result is None:
            return error(-32602, "Unknown tool.")
    else:
        return error(-32601, "Method not found.")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}
