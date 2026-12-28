import { useState } from 'react'
import {
  BookOpen,
  CircleCheck,
  Download,
  LoaderCircle,
  Play,
  Plug,
  TriangleAlert,
} from 'lucide-react'
import { api, reason, type Audit } from './data'
import { CopyButton } from './Player'
import { percent } from './RoundTrip'

// Cowork runs in the cloud, so it needs the public address even when this page is local.
const CONNECTOR = 'https://bulbul.neekhar.dev/api/cowork/mcp'

export function Cowork() {
  const [audit, setAudit] = useState<Audit>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run() {
    setBusy(true)
    setError('')
    try {
      try {
        setAudit(await api<Audit>('cowork/audit', {}))
      } catch {
        // Static Pages mirrors serve the saved audit over GET.
        setAudit(await api<Audit>('cowork/audit'))
      }
    } catch (e) {
      setAudit(undefined)
      setError(reason(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="panel cowork">
      <div>
        <h2>
          <Plug /> Cowork Connector
        </h2>
        <p className="muted mt-1">
          Give a Sarvam Cowork agent this voice QA audit. It can check for tag leaks every morning
          and draft the bug reports.
        </p>
      </div>
      <ol>
        <li>
          In <strong>Connectors</strong>, add a custom connector with this URL and no sign-in.
          <code className="connector">{CONNECTOR}</code>
        </li>
        <li>
          In <strong>Skills</strong>, upload <code>SKILL.md</code>. Add the findings report to a{' '}
          <strong>Knowledge Base</strong>.
        </li>
        <li>
          Attach them to an agent and schedule the audit. The skill has the text for a daily task.
        </li>
      </ol>
      <div className="flex flex-wrap gap-2">
        <CopyButton visible label="Copy Connector URL" value={CONNECTOR} />
        <a className="secondary compact" href="/api/cowork/skill" download="SKILL.md">
          <Download /> Download SKILL.md
        </a>
        <a className="secondary compact" href="/api/cowork/knowledge" download="FINDINGS.md">
          <BookOpen /> Download findings
        </a>
        <button className="primary compact" id="cowork" disabled={busy} onClick={run}>
          {busy ? <LoaderCircle className="animate-spin" /> : <Play />}
          Run Cowork Audit
        </button>
      </div>
      {error && (
        <p role="alert" className="amber">
          {error}
        </p>
      )}
      {audit && (
        <div className="audit" role="status">
          <span className="pills">
            <span className={'badge ' + (audit.verdict === 'healthy' ? '' : 'review')}>
              {audit.verdict === 'healthy' ? <CircleCheck /> : <TriangleAlert />}
              {audit.verdict === 'healthy' ? 'Healthy' : 'Needs attention'}
            </span>
            <span className="badge neutral">
              Baseline {percent(audit.baseline.avg_wer)} WER · {audit.baseline.languages} languages
            </span>
            <span className={'badge ' + (audit.tag_leaks.runs_with_leaks ? 'fail' : '')}>
              {audit.tag_leaks.runs_with_leaks} of {audit.tag_leaks.runs_checked} saved runs leaked
            </span>
            <span className="badge neutral">
              Last {audit.recent.hours} h: {audit.recent.runs} runs, {audit.recent.runs_with_leaks}{' '}
              with leaks
            </span>
          </span>
          {audit.open_high_severity_bugs.map((bug) => (
            <div key={bug.number}>
              <strong>
                Bug {bug.number} · {bug.product} · {bug.title}
              </strong>
              <p className="muted">{bug.workaround}</p>
              <p className="muted">
                Check again:{' '}
                {audit.recommended_checks
                  .filter((check) => check.bug_number === bug.number)
                  .map((check) => check.probe_id)
                  .join(', ')}
              </p>
            </div>
          ))}
          <p className="muted">
            Free: this uses saved evidence up to {audit.evidence_date}. The agent gets the same
            answer as JSON.
          </p>
        </div>
      )}
    </section>
  )
}
