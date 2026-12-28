import { useState, type ReactNode } from 'react'
import { ArrowLeft, ArrowUpRight, ChevronDown, ChevronRight, Download, Check, Headphones, Play, X, TriangleAlert, Shield, Languages as Globe, Grid2X2 } from 'lucide-react'
import type { Bug, Dossier, Languages, Severity, TestCell } from './evidence'
import { useArchive } from './archive'
import { supported } from './data'
import { compare } from './diff'
import { CopyButton, Recording, Unbroken } from './Player'
import { FixPreview } from './FixPreview'
import { QuickShield } from './Preflight'
import { Benchmark, BugRepeats, RepeatBadge, useComparison } from './Benchmark'
import { StressMatrix } from './StressMatrix'
import { percent } from './RoundTrip'
import savedBugs from './saved/bugs.json'
import savedLanguages from './saved/languages.json'

const levels: Severity[] = ['high', 'medium', 'low']
const coverage = { fixes: 'Fixes', warns: 'Warns', postflight: 'Postflight', unfixable: 'Upstream' }
const saved = savedBugs as Dossier
const HERO_BUGS = saved.hero_bug_ids
const featured: Record<number, [string, string]> = {
  13: ['A caller hears 1.37s of buzz before “What?!”', 'Word error rate (WER) is 0%. The waveform marks the buzz in red.'],
  1: ['The voice greets callers with “less than calm”', 'It reads all four unsupported cues aloud. WER reaches 87.5%.'],
  7: ['A customer writes down the wrong order code', 'The voice spells IND as I D N. Every digit is correct.'],
  12: ['A Gujarati bill’s deadline changes from 2026 to 2-02-26', 'The voice reads ૨૦૨૬ digit by digit. Dictate turns the year into a date.'],
}
function report(bug: Bug) {
  const base = typeof location !== 'undefined' ? location.href : 'https://bulbul.neekhar.dev/'
  return [
    '## #' + bug.id + ' ' + bug.title,
    [bug.severity, ...bug.products, bug.source_suite, bug.clip_count_label].join(' · '),
    bug.summary,
    ...(bug.script ? ['### Script', '    ' + bug.script.split('\n').join('\n    ')] : []),
    ...(bug.transcript ? ['### Saaras', '    ' + bug.transcript] : []),
    '**Expected** ' + bug.expected,
    '**Heard / observed** ' + bug.actual,
    ...(bug.disagreement_chain ?? []).map(s => '- ' + s.stage + ' (' + s.status + ') ' + s.output + ' ' + (s.note || '')),
    ...(bug.waveform_regions ?? []).map(r => '- ' + r.start_s + '–' + r.end_s + 's ' + r.label),
    ...(bug.audio_url ? ['[Recording](' + new URL(bug.audio_url, base).href + ')'] : []),
    '**Request IDs** ' + (bug.request_ids.join(', ') || 'Unavailable'),
    '**Workaround** ' + bug.workaround,
    '**Suggested fix** ' + bug.suggested_fix,
    '[View finding](' + new URL('#/bug/' + bug.id, base).href + ')',
  ].join('\n\n')
}

async function download(dossier: Dossier) {
  let markdown: string
  try {
    if (!await supported('findings/export.md')) throw Error()
    const response = await fetch('/api/findings/export.md', {signal: AbortSignal.timeout(5000)})
    if (!response.ok || /html|json/i.test(response.headers.get('content-type') ?? '')) throw Error()
    markdown = await response.text()
    if (!markdown.trim()) throw Error()
  } catch {
    markdown = '# Sarvam Voice Lab\n\n' + dossier.bugs.map(report).join('\n\n')
  }
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([markdown], {type: 'text/markdown;charset=utf-8'}))
  a.download = 'sarvam-voice-lab-bugs.md'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

function Badges({bug}: {bug: Bug}) {
  return <>
    <span className={'severity ' + bug.severity}>{bug.severity}</span>
    <span className="product-tags">{bug.products.map(name => <span className="label" key={name}>{name}</span>)}</span>
    <span className="muted">{bug.clip_count_label}</span>
    <span className={'coverage ' + bug.shield_coverage}><Shield />{coverage[bug.shield_coverage]}</span>
  </>
}

function Comparison({bug}: {bug: Bug}) {
  const left = (bug.expected_text || bug.expected).split(/\s+/)
  const right = (bug.expected_text && bug.transcript || bug.actual).split(/\s+/)
  const {removed, added} = compare(left,right)
  return <div className="contrast">
    {[left,right].map((words, i) => <div key={i}>
      <h3>{i ? bug.expected_text ? 'Heard by Saaras' : 'Observed' : 'Expected'}</h3>
      <p>{words.map((word, j) =>
        <span key={j} className={(i ? added : removed).has(j) ? (i ? 'added' : 'expected') : ''}>{word} </span>)}</p>
    </div>)}
  </div>
}

function Detail({bug, repeats}: {bug?: Bug; repeats: ReturnType<typeof useComparison>['repeats']}) {
  const primaryRepeat = bug ? repeats?.cases.find(row => row.bug_id === bug.id && (!row.text || row.text === bug.script)) : undefined
  return <article className="detail">
    <a href="#/" className="quiet"><ArrowLeft/> All findings</a>
    {!bug ? <h1>Finding unavailable</h1> : <>
      <div className="detail-head">
        <div>
          <div className="eyebrow">Bug #{bug.id} · {bug.source_suite} suite</div>
          <h1><Unbroken text={bug.title}/></h1>
        </div>
        <CopyButton visible label="Copy Bug Report" value={report(bug)} />
      </div>
      <div className="flex gap-3 flex-wrap items-center"><Badges bug={bug}/><RepeatBadge row={primaryRepeat}/></div>
      <p className="synopsis">{bug.summary}</p>
      {!!bug.disagreement_chain?.length && <section className="panel notes">
        <h2>Where the systems disagreed</h2>
        <ol className="chain">
          {bug.disagreement_chain.map((s,i) => {
            const Icon = s.status === 'ok' ? Check : s.status === 'warn' ? TriangleAlert : X
            return <li key={i}>
              <span className={'badge ' + (s.status === 'ok' ? 'neutral' : s.status === 'fail' ? 'fail' : 'review')}><Icon aria-label={s.status}/></span>
              <div><strong>{s.stage}</strong><p>{s.output}</p>{s.note && <p className="muted">{s.note}</p>}</div>
            </li>
          })}
        </ol>
      </section>}
      <Recording label="Saved recording" compact={false} src={bug.audio_url} regions={bug.waveform_regions}/>
      <BugRepeats bugId={bug.id} repeats={repeats}/>
      <div className="detail-grid">
        <section className="panel notes">
          <h2>Expected vs heard</h2>
          {bug.expected_text && <><p>{bug.expected}</p><p className="observation">{bug.actual}</p></>}
          <Comparison bug={bug}/>
          {bug.script && <details className="raw-speech"><summary>Recorded script {bug.wer != null && '· ' + percent(bug.wer) + ' WER'}</summary>
            <p>{bug.script}</p>{!bug.expected_text && <><h3>Saaras</h3><p>{bug.transcript}</p></>}</details>}
        </section>
        <section className="panel notes">
          <h2>Workaround</h2><p>{bug.workaround}</p>
          <h2>Suggested fix</h2><p>{bug.suggested_fix}</p>
          <h3>Request IDs</h3>
          {bug.request_ids.length ? bug.request_ids.map((r,i) => <code key={i}>{r}</code>) : 'Unavailable'}
        </section>
      </div>
    </>}
  </article>
}

function Cell({cell}: {cell: TestCell}) {
  const status = cell.leaks ? 'fail' : cell.status
  const name = ({pass: 'Pass', ok: 'Pass', warn: 'Review', warning: 'Review', fail: 'Fault'} as Record<string,string>)[status]
  return <td>
    <span className={'cell ' + (cell.leaks ? 'fail' : status)}>{name || 'Not tested'}</span>
    {cell.wer != null && <small>{percent(cell.wer)}</small>}
    {cell.leaks != null && <small>{cell.leaks} leaks</small>}
    {cell.note && <small>{cell.note}</small>}
  </td>
}

function LanguageGrid({held}: {held: string[]}) {
  const {languages} = useArchive<Languages>('findings/languages', savedLanguages, d => !!d.languages?.length)
  return <section className="panel languages">
    <h2><Globe/> Language coverage</h2>
    <p className="muted">Percentages show word error rate (WER).</p>
    <table>
      <thead><tr><th>Language</th><th>Baseline</th><th>Expressive tags</th><th>Native numerals</th></tr></thead>
      <tbody>{languages.map(l => <tr key={l.code}>
        <th scope="row">{l.name}</th>
        <Cell cell={l.baseline}/><Cell cell={l.expressive_tags}/><Cell cell={l.native_numerals}/>
      </tr>)}</tbody>
    </table>
    <p className="held"><strong>What held up</strong> {held[0]}</p>
  </section>
}

function Highlights({bugs, study}: {bugs: Bug[]; study: ReturnType<typeof useComparison>}) {
  return <>
    <section className="heroes" aria-label="Featured recordings">
      {HERO_BUGS.map(hero => {
        const b = bugs.find(b => b.id === hero) ?? saved.bugs.find(b => b.id === hero)!
        const [title, consequence] = featured[hero] ?? [b.title, b.summary]
        const repeat = study.repeats?.cases.find(row => row.bug_id === hero && row.text === b.script)
        return <article className="panel hero" key={hero}>
          <a href={'#/bug/' + hero}>
            <span className="eyebrow">Bug #{hero} / {b.products.join(' · ')}<RepeatBadge row={repeat}/><ArrowUpRight/></span>
            <h2><Unbroken text={title}/></h2>
            <p className="muted">{consequence}</p>
          </a>
          <Recording src={b.audio_url} label={b.title} regions={hero === 13 ? b.waveform_regions : undefined}/>
          {hero !== 13 && b.script && <FixPreview script={b.script} language={hero === 12 ? 'gu-IN' : 'en-IN'}/>}
        </article>
      })}
    </section>
    <Benchmark {...study}/>
  </>
}

export function Findings({id, children}: {id?: number; children: ReactNode}) {
  const dossier = useArchive<Dossier>('findings/bugs', saved, d => !!d.summary && !!d.bugs?.length)
  const study = useComparison()
  const {summary} = dossier
  const bugs = dossier.bugs.map(b => {
    const local = saved.bugs.find(s => s.id === b.id && s.main_probe_id === b.main_probe_id)
    const recording = b.evidence_clips?.find(c => c.probe_id === b.main_probe_id)
    const sameTake = local?.request_ids.includes(recording?.request_id ?? b.request_ids[0])
    return { ...local, ...b, ...recording && {script: recording.script, transcript: recording.transcript, wer: recording.wer},
      audio_url: local && sameTake ? local.audio_url : b.audio_url || local?.audio_url || null }
  })
  const [severity, setSeverity] = useState<Severity>()
  const [product, setProduct] = useState('')
  const [all, expand] = useState(false)
  const [probes, showProbes] = useState(false)
  if (id !== undefined) return <Detail bug={bugs.find(b => b.id === id)} repeats={study.repeats}/>
  const products = [...new Set(bugs.flatMap(b => b.products))]
  const rows = bugs.filter(b => (!severity || severity === b.severity) && (!product || b.products.includes(product)))
    .sort((a,b) => levels.indexOf(a.severity) - levels.indexOf(b.severity) || a.id - b.id)
  // The lab also includes the Voice Agents calls and recordings outside the scored matrix.
  const archive = summary.total_bugs === savedBugs.summary.total_bugs &&
    summary.total_clips === savedBugs.summary.total_clips && summary.products_count === savedBugs.summary.products_count
  return <div className="verdict">
    <section className="verdict-head">
      <div>
        <div className="eyebrow">Voice QA / {summary.total_bugs} findings · {archive || summary.total_clips === 90 ? '90+' : summary.total_clips} clips</div>
        <h1>Hear the bug. <span>See why WER missed it.</span></h1>
        <p className="muted mt-2">Listen to real speech glitches across Indian languages, then test your own script before it goes live.</p>
      </div>
      <div className="verdict-actions">
        <a className="ear-link" href="#/ear-test"><Headphones/>Can Your Ear Beat WER? <span>30s</span></a>
        <a className="quiet" href="/demo-v3.mp4" target="_blank" rel="noreferrer"><Play fill="currentColor"/>Watch 60s Demo Film</a>
      </div>
    </section>
    <QuickShield/>
    <Highlights bugs={bugs} study={study}/>
    <div className="totals">
      <div><h2>{summary.total_bugs} bugs · {archive ? 6 : summary.products_count} products · {archive || summary.total_clips === 90 ? '90+' : summary.total_clips} clips</h2>
        {archive && <p className="muted">Includes Voice Agents · {summary.total_clips} clips in the probe matrix · 320 repeat trials</p>}</div>
      <div className="severity-bar" role="group" aria-label="Filter by severity">
        {levels.map(level => <button key={level} className={level} style={{flex:summary[level]}}
          aria-pressed={level === severity} onClick={() => {setSeverity(level === severity ? undefined : level);expand(false)}}>
          {level} {summary[level]}
        </button>)}
      </div>
    </div>
    <section className="catalogue">
      <div className="catalogue-head">
        <h2>{severity ? severity[0].toUpperCase()+severity.slice(1)+' severity' : 'All findings'} <code>{rows.length}</code></h2>
        <button className="secondary compact" onClick={() => download({...dossier,bugs})}><Download/>Export All Bugs (.md)</button>
        <div className="filters">
          {['', ...products].map(p => <button key={p} aria-pressed={product === p} onClick={() => {setProduct(p);expand(false)}}>{p || 'All products'}</button>)}
          {severity && <button onClick={() => setSeverity(undefined)}>Clear severity <X/></button>}
        </div>
      </div>
      <div className="panel">
        {rows.slice(0,all ? undefined : 6).map(b => <a key={b.id} href={'#/bug/' + b.id} className="bug-row">
          <code>#{String(b.id).padStart(2,'0')}</code><strong><Unbroken text={b.title}/></strong><Badges bug={b}/><ChevronRight/>
        </a>)}
        {!rows.length && <p className="p-5 muted">No findings match both filters.</p>}
        {rows.length > 6 && <button className="more-bugs" aria-expanded={all} onClick={() => expand(!all)}>
          {all ? 'Show fewer' : 'Show all ' + rows.length} <ChevronDown className={all ? 'rotate-180' : ''}/>
        </button>}
      </div>
    </section>
    <LanguageGrid held={summary.what_held_up}/>
    <details className="fold" open={probes} onToggle={e => showProbes(e.currentTarget.open)}>
      <summary><Grid2X2/> All Probes <ChevronDown/></summary>
      {probes && <><StressMatrix/><h2 className="mb-4">Stress test history</h2>{children}</>}
    </details>
  </div>
}
