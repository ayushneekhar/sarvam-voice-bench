import { useEffect, useState } from 'react'
import { ChevronDown, Grid2X2, Volume2 } from 'lucide-react'
import { verdict, probeSuites, languageName, type ProbeCase, type ProbeSuite } from './data'
import { Evidence, percent, Score } from './RoundTrip'

const filters = {
  'All cases': () => true,
  'Faults': (c: ProbeCase) => verdict(c) === 'fail',
  'Warnings': (c: ProbeCase) => verdict(c) === 'warn',
  'Word errors': (c: ProbeCase) => c.wer > 0,
  'Tag leaks': (c: ProbeCase) => c.tag_leaks.length > 0,
  'With audio': (c: ProbeCase) => !!c.clip_url,
}

function Meter({ label, value, fraction }: { label: string; value: string; fraction: number }) {
  return (
    <span>
      <span className="flex justify-between gap-1 mb-1">
        <span className="muted">{label}</span>
        <code>{value}</code>
      </span>
      <span className="track">
        <span style={{ width: 100 * fraction + '%' }} />
      </span>
    </span>
  )
}

export function StressMatrix() {
  const [suites, setSuites] = useState<ProbeSuite[]>()
  const [index, select] = useState(0)
  const [filter, setFilter] = useState<keyof typeof filters>('All cases')
  useEffect(() => {
    let active = true
    probeSuites()
      .then((suites) => {
        if (active) setSuites(suites)
      })
      .catch(() => {
        if (active) setSuites([])
      })
    return () => {
      active = false
    }
  }, [])

  if (!suites)
    return (
      <p role="status" className="panel empty">
        Loading stress probes…
      </p>
    )
  if (!suites.length) return <p>Probe archive unavailable.</p>
  const suite = suites[index]
  const rows = suite.cases.filter(filters[filter])
  const maxLatency = Math.max(1, ...suites.map((s) => s.metrics.avg_tts_ms))
  const maxWer = Math.max(1, ...suites.map((s) => s.metrics.avg_wer))
  return (
    <section className="matrix">
      <div className="flex flex-wrap gap-2 items-center justify-between">
        <h2>
          <Grid2X2 /> Stress Probe Matrix
        </h2>
        <span className="badge neutral">Saved results</span>
      </div>
      <div className="suite-grid">
        {suites.map(({ id, title, cases, metrics: m }, i) => (
          <button
            key={id}
            aria-pressed={i === index}
            className="panel suite"
            onClick={() => {
              select(i)
              setFilter('All cases')
            }}
          >
            <strong>{title}</strong>
            <span className="flex justify-between gap-1 muted">
              <span>
                {cases.length} {cases.length === 1 ? 'case' : 'cases'}
              </span>
              <span className="muted">{m.leak_count} tag leaks</span>
            </span>
            <span className="suite-status">
              {(['fail','warn','pass','unknown'] as const).map(status => {
                const count = cases.filter(c => verdict(c) === status).length
                return count > 0 && <span key={status} className={'badge ' + ({fail: 'fail', warn: 'review', pass: '', unknown: 'neutral'})[status]}>{count} {status}</span>
              })}
            </span>
            <Meter label="Avg WER" value={percent(m.avg_wer)} fraction={m.avg_wer / maxWer} />
            <Meter
              label="Avg TTS"
              value={Math.round(m.avg_tts_ms) + ' ms'}
              fraction={m.avg_tts_ms / maxLatency}
            />
          </button>
        ))}
      </div>
      <div className="panel probes">
        <h2>
          {suite.title}
          {suite.day && <span className="label">Day {suite.day}</span>}
        </h2>
        <p className="muted mt-1">{suite.summary}</p>
        {suite.findings?.map((f) => (
          <details className="finding-note" key={f.title}>
            <summary>
              <span>{f.title}</span>
              <ChevronDown />
            </summary>
            <p>
              <strong>Expected</strong> {f.expected}
            </p>
            <p>
              <strong>Observed</strong> {f.actual}
            </p>
            <p>
              <strong>Workaround</strong> {f.workaround}
            </p>
          </details>
        ))}
        <div className="probe-filters flex flex-wrap gap-2 my-4">
          {(Object.keys(filters) as (keyof typeof filters)[]).map((key) => (
            <button
              key={key}
              className={'compact ' + (key === filter ? 'primary' : 'secondary')}
              aria-pressed={key === filter}
              onClick={() => setFilter(key)}
            >
              {key}
            </button>
          ))}
        </div>
        {!rows.length && <p className="muted">No matching cases in this suite.</p>}
        {rows.map((c, i) => (
          <details
            key={suite.id + filter + c.id}
            open={i === 0}
            onToggle={(e) => {
              if (!e.currentTarget.open) e.currentTarget.querySelector('audio')?.pause()
            }}
          >
            <summary>
              <span className="flex gap-2 items-center flex-wrap">
                {c.category} <span className="muted">{languageName(c.language)}</span>
                {c.clip_url && <Volume2 aria-label="Recording available" className="muted" />}
              </span>
              <Score result={c} />
              <ChevronDown />
            </summary>
            <Evidence
              result={c}
              script={c.script}
              language={c.language}
              clip={c.clip_url}
              request={c.request_id}
              demo={false}
              title={'Bulbul · ' + suite.title + ' · ' + c.category}
              context={[
                'Case: ' + c.id,
                'Synthesize the script with Bulbul and transcribe the clip with Saaras.',
                c.note,
                ...(suite.findings ?? [])
                  .filter((f) => f.probes.includes(c.id))
                  .map((f) => f.title + '\n' + f.actual),
              ].join('\n')}
            />
            {c.note && <p className="muted my-4">{c.note}</p>}
          </details>
        ))}
      </div>
    </section>
  )
}
