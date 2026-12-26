import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ArrowUpRight,
  ChartNoAxesColumn,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  History,
  LoaderCircle,
  Mic,
  Scale,
  ShieldCheck,
  Stethoscope,
  TriangleAlert,
  X,
} from 'lucide-react'
import {
  api,
  clipFor,
  judgeModels,
  languageName,
  reason,
  summarize,
  titleCase,
  type Analysis,
  type BenchmarkRun,
  type Benchmarks,
  type Comparison,
  type Dictation,
  type Evaluation,
  type JudgeModel,
} from './data'
import { demoAnalysis, demoComparison, demoMeaning, simulate } from './demo'
import { compare, words } from './diff'
import { CopyButton, Player } from './Player'
import { compareMeaning, QualityPills, SecondOpinion, type Meaning } from './Quality'
import { Highlight } from './Studio'

const pct = (value: number) => (value * 100).toFixed(1) + '%'

export function Dialog({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={close}
      aria-label={title}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="dialog-inner">
        <div className="flex justify-between items-center gap-2 mb-5">
          <h2>{title}</h2>
          <button className="quiet" onClick={close} aria-label="Close">
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}

function Leak({ run }: { run: BenchmarkRun }) {
  return run.tag_leak_detected ? (
    <span className="badge fail">
      <TriangleAlert />
      {run.leaked_tags.length} {run.leaked_tags.length === 1 ? 'tag' : 'tags'} leaked
    </span>
  ) : (
    <span className="badge">
      <CircleCheck />
      No tag leak
    </span>
  )
}

function report(r: BenchmarkRun, demo: boolean) {
  const block = (value: string) =>
    value
      .split('\n')
      .map((line) => '    ' + line)
      .join('\n')
  return [
    '## Bulbul speech report' + (demo ? ' (simulated)' : ''),
    '- Language: ' + languageName(r.language_code) + ' (' + r.language_code + ')',
    '- Voice: ' + titleCase(r.speaker) + ' (' + r.speaker + ')',
    '- Request ID: ' + r.request_id,
    '- WER: ' + pct(r.wer) + ' · CER: ' + pct(r.cer),
    '- Latency: Bulbul ' + r.tts_latency_ms + ' ms · Saaras ' + r.asr_latency_ms + ' ms',
    '- Leaked tags: ' + (r.leaked_tags.map((tag) => '`' + tag + '`').join(', ') || 'None'),
    '- API warnings: ' + (r.warnings.join(' / ') || 'None'),
    ...(demo
      ? []
      : ['- Clip: https://bulbul.neekhar.dev/api/clips/' + encodeURIComponent(r.id) + '.wav']),
    '',
    '### Script',
    '',
    block(r.raw_text),
    '',
    '### Expected',
    '',
    block(r.expected_text),
    '',
    '### Saaras transcript',
    '',
    block(r.asr_transcript),
  ].join('\n')
}

export function RunDetail({
  run,
  featured,
  before,
  retested,
  demo,
  load,
  close,
}: {
  run: BenchmarkRun
  featured: boolean
  before?: BenchmarkRun
  retested: (next: BenchmarkRun) => void
  demo: boolean
  load: (text: string) => void
  close: () => void
}) {
  const active = useRef(true)
  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
    }
  }, [])
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [analysis, setAnalysis] = useState<Analysis>()
  const [meaning, setMeaning] = useState<Meaning>()
  const [dictation, setDictation] = useState<Dictation>()
  const [judge, setJudge] = useState<JudgeModel>(judgeModels[0])
  const [comparison, setComparison] = useState<Comparison>()
  async function ask(name: string, action: () => Promise<void>) {
    setBusy(name)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(reason(e))
    } finally {
      setBusy('')
    }
  }
  const diagnose = () =>
    ask('diagnose', async () =>
      setAnalysis(demo ? demoAnalysis(run) : await api<Analysis>('analyze-run/' + run.id, {})),
    )
  const secondOpinion = () =>
    ask('opinion', async () =>
      setComparison(
        demo
          ? demoComparison(run, judge)
          : await api<Comparison>('token-factory/compare', { run_id: run.id, model: judge }),
      ),
    )
  const checkMeaning = () =>
    ask('meaning', async () => {
      const { raw_text: text, language_code, asr_transcript: transcript } = run
      setMeaning(
        demo
          ? demoMeaning
          : await compareMeaning(
              api<Evaluation>('prism/evaluate', { text, language_code, transcript }),
              text,
              transcript,
            ),
      )
    })
  const kept = meaning?.gate?.verdict
  const compareDictate = () =>
    ask('dictate', async () => {
      const form = new FormData()
      form.set('clip_id', run.id)
      form.set('language_code', run.language_code)
      setDictation(
        demo
          ? { text: run.expected_text, transcript: run.asr_transcript, language_code: null }
          : await api<Dictation>('dictate', form),
      )
    })
  const left = words(run.expected_text),
    right = words(run.asr_transcript)
  const { removed, added } = compare(left, right)
  function transcript(list: string[], changes: Set<number>, className: string) {
    return (
      <p>
        {list.length
          ? list.map((w, i) => (
              <Fragment key={i}>
                {i > 0 && ' '}
                <span className={changes.has(i) ? className : ''}>{w}</span>
              </Fragment>
            ))
          : '—'}
      </p>
    )
  }
  return (
    <Dialog
      title={
        featured
          ? 'Saved tag leak · Free replay'
          : demo
            ? 'Simulated stress test'
            : 'Stress test results'
      }
      close={close}
    >
      {before && (
        <div className="diagnosis" role="status">
          <h3>Before vs After</h3>
          <code>
            {pct(before.wer)} WER · {before.leaked_tags.length} leaks → {pct(run.wer)} WER ·{' '}
            {run.leaked_tags.length} leaks
          </code>
        </div>
      )}
      <div className="flex items-center flex-wrap gap-3">
        {languageName(run.language_code)} · {titleCase(run.speaker)}
        <Leak run={run} /> {run.leaked_tags.join(', ')}
      </div>
      <div className="metrics flex flex-wrap gap-4 mt-4">
        <code>WER {pct(run.wer)}</code>
        <code>CER {pct(run.cer)}</code>
        <code>{run.warnings.length} API warnings</code>
        <code>ASR {Math.round(run.asr_latency_ms)} ms</code>
      </div>
      <div className="my-3">
        <CopyButton visible label="Copy bug report" value={report(run, demo)} />
      </div>
      {featured && <Player clip={clipFor(run, false)} autoPlay />}
      <div className="diff">
        <h3>Original script</h3>
        <p>
          <Highlight text={run.raw_text} />
        </p>
        <h3>Expected spoken text</h3>
        {transcript(left, removed, 'removed')}
        <h3>Sarvam Saaras ASR transcript</h3>
        {transcript(right, added, 'added')}
        {dictation && (
          <>
            <h3>Sarvam Dictate, finished text{demo && ' (simulated)'}</h3>
            {transcript(words(dictation.text), compare(left, words(dictation.text)).added, 'added')}
          </>
        )}
      </div>
      <div className="flex flex-wrap gap-2 mb-4">
        <button className="secondary compact" disabled={!!busy} onClick={diagnose}>
          {busy === 'diagnose' ? <LoaderCircle className="animate-spin" /> : <Stethoscope />}
          {busy === 'diagnose' ? 'Sarvam 105B is thinking…' : 'Diagnose with Sarvam 105B'}
        </button>
        <div className="split judge">
          <button
            className="secondary compact"
            disabled={!!busy}
            id="opinion"
            title="Sarvam 105B and an open-weight model judge this run separately"
            onClick={secondOpinion}
          >
            {busy === 'opinion' ? <LoaderCircle className="animate-spin" /> : <Scale />}
            {busy === 'opinion' ? 'Asking both models…' : 'Second opinion (Token Factory)'}
          </button>
          <label className="secondary compact">
            <span>{judge}</span>
            <ChevronDown />
            <select
              aria-label="Model for the second opinion"
              value={judge}
              disabled={!!busy}
              onChange={(e) => setJudge(e.target.value as JudgeModel)}
            >
              {judgeModels.map((model) => (
                <option key={model}>{model}</option>
              ))}
            </select>
          </label>
        </div>
        <button className="secondary compact" disabled={!!busy} onClick={compareDictate}>
          {busy === 'dictate' ? <LoaderCircle className="animate-spin" /> : <Mic />}
          Compare with Dictate
        </button>
        <button className="secondary compact" disabled={!!busy} id="meaning" onClick={checkMeaning}>
          {busy === 'meaning' ? <LoaderCircle className="animate-spin" /> : <ShieldCheck />}
          Check meaning
        </button>
      </div>
      {error && (
        <p role="alert" className="amber mb-3">
          {error}
        </p>
      )}
      {comparison && <SecondOpinion result={comparison} demo={demo} />}
      {meaning && (
        <div className="diagnosis" role="status">
          <h3>Meaning, by Sarvam Prism and Token Factory{demo && ' (simulated)'}</h3>
          <QualityPills {...meaning} />
          {kept && (
            <p className="mt-2">
              {kept === 'pass'
                ? run.wer > 0.1
                  ? 'The words differ but the message survived, so WER may be counting spelling or script.'
                  : 'The message survived the round trip.'
                : kept === 'fail'
                  ? 'The listener would hear a different message.'
                  : 'Prism is not sure that the message survived. Listen to the clip.'}
            </p>
          )}
        </div>
      )}
      {analysis && (
        <div className="diagnosis" role="status">
          <h3>Diagnosis{demo && ' (simulated)'}</h3>
          <p>{analysis.summary}</p>
          {analysis.causes.length > 0 && (
            <ul>
              {analysis.causes.map((cause, i) => (
                <li key={i}>{cause}</li>
              ))}
            </ul>
          )}
          {analysis.tag_notes && <p>{analysis.tag_notes}</p>}
          {analysis.suggested_script && (
            <>
              <h3>Suggested script</h3>
              <p>
                <Highlight text={analysis.suggested_script} />
              </p>
              {!demo && <p className="muted">Retests are saved to the public bench history.</p>}
              <div className="flex flex-wrap gap-2">
                <button
                  className="primary compact"
                  disabled={!!busy}
                  onClick={() =>
                    ask('retest', async () => {
                      const script = {
                        text: analysis.suggested_script,
                        language_code: run.language_code,
                        speaker: run.speaker,
                        preset_id: null,
                      }
                      const next = demo
                        ? simulate(script)
                        : await api<BenchmarkRun>('stress-test', script)
                      if (active.current) retested(next)
                    })
                  }
                >
                  {busy === 'retest' ? 'Retesting…' : 'Apply fix & retest'}
                </button>
                <button
                  disabled={!!busy}
                  className="secondary compact"
                  onClick={() => load(analysis.suggested_script)}
                >
                  Load in Studio <ArrowUpRight />
                </button>
              </div>
            </>
          )}
        </div>
      )}
      {run.warnings.map((w, i) => (
        <p className="amber mb-3" key={i}>
          {w}
        </p>
      ))}
      {!featured && <Player clip={clipFor(run, demo)} />}
    </Dialog>
  )
}

export function Bench({
  data,
  inspect,
}: {
  data: Benchmarks
  inspect: (run: BenchmarkRun) => void
}) {
  const suites = {
    benchmark: '11-Language Baseline',
    probe: 'Leak Probes',
    community: 'Community Runs',
  }
  const [suite, setSuite] = useState<keyof typeof suites>('benchmark')
  const { runs, summary: s } = summarize(
    data.runs.filter((r) => {
      const legacy =
        r.preset_id === 'en-leak-probe' || r.raw_text.includes('<calm>')
          ? 'probe'
          : r.preset_id && !r.preset_id.includes('hinglish')
            ? 'benchmark'
            : 'community'
      return (r.suite ?? legacy) === suite
    }),
  )
  const [filter, setFilter] = useState('')
  const rows = runs.filter((r) => !filter || r.language_code === filter)
  const metrics = [
    ['Total runs', s.total_runs],
    ['Avg WER', pct(s.avg_wer)],
    ['Avg CER', pct(s.avg_cer)],
    ['Leak-free runs', pct(1 - s.tag_leak_rate)],
    ['Avg TTS latency', Math.round(s.avg_tts_latency_ms) + ' ms'],
  ]
  const groups = Object.entries(s.by_language).map(([language_code, group]) => ({
    language_code,
    avg_wer: group.avg_wer,
  }))
  const max = Math.max(0.01, ...groups.map((g) => g.avg_wer))
  return (
    <>
      <div className="flex flex-wrap gap-2 mb-4">
        {(Object.keys(suites) as (keyof typeof suites)[]).map((key) => (
          <button
            key={key}
            aria-pressed={suite === key}
            className={(suite === key ? 'primary' : 'secondary') + ' compact'}
            onClick={() => {
              setSuite(key)
              setFilter('')
            }}
          >
            {suites[key]}
          </button>
        ))}
      </div>
      <section className="panel kpis">
        {metrics.map(([label, value], i) => (
          <div key={label}>
            <h3>{label}</h3>
            <code className={i === 3 ? 'mint' : ''}>{s.total_runs || !i ? value : '—'}</code>
          </div>
        ))}
      </section>
      {runs.length === 0 ? (
        <div className="panel empty">No saved runs in this suite yet.</div>
      ) : (
        <div className="bench-layout">
          <section className="panel breakdown">
            <h2>
              <ChartNoAxesColumn />
              WER by language
            </h2>
            <p className="muted mb-4">Select a language to filter history.</p>
            {groups.map((g) => (
              <button
                className="language-bar"
                key={g.language_code}
                aria-pressed={filter === g.language_code}
                onClick={() => setFilter(filter === g.language_code ? '' : g.language_code)}
              >
                <span className="flex justify-between mb-2">
                  {languageName(g.language_code)}
                  <code>{pct(g.avg_wer)}</code>
                </span>
                <span className="track">
                  <span style={{ width: (100 * g.avg_wer) / max + '%' }} />
                </span>
              </button>
            ))}
          </section>
          <section className="panel history min-w-0">
            <div className="flex justify-between items-center mb-4">
              <h2>
                <History /> Run history
              </h2>
              {filter && (
                <button className="quiet" onClick={() => setFilter('')}>
                  Clear filter <X />
                </button>
              )}
            </div>
            <table>
              <thead>
                <tr>
                  <th>Language</th>
                  <th>Voice</th>
                  <th>WER</th>
                  <th>CER</th>
                  <th>TTS</th>
                  <th>Tag check</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} onClick={() => inspect(r)}>
                    <td>
                      <button aria-label={'Inspect ' + r.id}>
                        {languageName(r.language_code)}
                        <small>
                          {new Date(r.created_at).toLocaleString(undefined, {
                            month: 'short',
                            day: 'numeric',
                            hour: '2-digit',
                            minute: '2-digit',
                          })}
                        </small>
                      </button>
                    </td>
                    <td>{titleCase(r.speaker)}</td>
                    <td>{pct(r.wer)}</td>
                    <td>{pct(r.cer)}</td>
                    <td>{Math.round(r.tts_latency_ms)} ms</td>
                    <td>
                      <Leak run={r} />
                    </td>
                    <td>
                      <ChevronRight />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}
    </>
  )
}
