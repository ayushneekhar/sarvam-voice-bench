import { useState } from 'react'
import { AudioLines, ChevronDown, Timer } from 'lucide-react'
import { useArchive } from './archive'
import { Recording } from './Player'
import { percent } from './RoundTrip'
import saved from './data/comparison.json'
import savedRepeats from './data/repeats.json'
import savedBugs from './saved/bugs.json'

type Comparison = typeof saved.benchmark1_comparisons[number]
type Take = Comparison['baseline'] | Comparison['latest']
type ModelRuns = {trials: number; failures: number; wilson_95?: number[]}
type Repeat = {id: string; bug_id: number; title: string; text?: string; models?: Record<string, ModelRuns | undefined>}
type RepeatsData = {recorded_to?: string; cases: Repeat[]; bug12_clips?: Record<string, {audio_url?: string | null; request_id?: string}>}
type Report = {comparison: typeof saved; repeats?: RepeatsData | null}
type Payload = Report | (typeof saved & Pick<Report, 'repeats'>)
const bundled: Report = {comparison: saved, repeats: savedRepeats as RepeatsData}

const scenarios: Record<string, string> = {
  'punct-onset-en': '“What?!” · English',
  'expr-tags-hi': 'Emotion cues · Hindi',
  'closing-tag-en': 'Closing tags · English',
  'unsupported-html-en': 'HTML and unsupported tags',
  'order-upi-en': 'Order code and UPI',
  'codemix-hinglish': 'Hinglish',
  'codemix-tanglish': 'Tanglish',
  'gujarati-numerals-gu': 'Gujarati bill',
  'long-form-hi': 'Long story · Hindi',
}

// Four takes already ship with their corresponding bug reports.
const recordings = new Map(saved.benchmark1_comparisons.flatMap(row =>
  [row.baseline, row.latest].map(take => {
    const local = savedBugs.bugs.find(b => b.request_ids[0] === take.request_id)
    return [take.clip_id, local?.audio_url ?? '/evidence/ab-' + take.clip_id + '.mp3'] as const
  }),
))

export function comparisonAudio(take: Take & {audio_url?: string}) {
  return recordings.get(take.clip_id) ?? take.audio_url ?? '/api/clips/' + encodeURIComponent(take.clip_id) + '.wav'
}

export function validComparison(payload: Payload) {
  const data = 'comparison' in payload ? payload.comparison : payload
  const streaming = data.benchmark2_streaming
  const transports = streaming?.turns?.[0]?.transports
  return !!data.benchmark1_summary && !!data.benchmark1_comparisons?.length &&
    data.benchmark1_comparisons.every(row => [row.baseline, row.latest].every(take =>
      take?.clip_id && take.dsp && Number.isFinite(take.adjusted_wer))) &&
    !!data.capability_discovery?.latest_tts && [
      streaming?.summary?.latest_rest_avg_ms, streaming?.summary?.latest_stream_avg_playable_ttfb_ms,
      transports?.latest_rest?.tts_latency_ms, transports?.latest_http_stream?.ttfb_playable_ms,
      transports?.baseline_ws_stream?.ttfb_playable_ms,
    ].every(Number.isFinite)
}

export function useComparison(): Report {
  const result = useArchive<Payload>('findings/comparison', bundled, validComparison)
  return {
    comparison: 'comparison' in result ? result.comparison : result,
    repeats: Array.isArray(result.repeats?.cases) ? result.repeats : savedRepeats,
  }
}

function Audition({rows}: {rows: Comparison[]}) {
  const [id, setId] = useState('punct-onset-en')
  const row = rows.find(item => item.id === id) ?? rows[0]
  return <div className="audition">
    <label className="field">
      <span>
        <AudioLines/>
        <select aria-label="Compare recordings" value={row.id} onChange={event => setId(event.target.value)}>
          {rows.map(item => <option key={item.id} value={item.id}>{scenarios[item.id] ?? item.title}</option>)}
        </select>
        <ChevronDown/>
      </span>
    </label>
    <p className="muted">Same script · {row.same_voice_actor ? 'Same voice actor' : 'Different voice actors'}</p>
    <div className="pairs">
      {(['baseline', 'latest'] as const).map((side, index) => {
        const take = row[side]
        const model = index ? 'Latest TTS' : 'bulbul:v3'
        const start = take.dsp.first_word_start_ms
        return <div key={side}>
          <h3><span className="label">{index ? 'B' : 'A'}</span>{model}</h3>
          <Recording label={model} src={comparisonAudio(take)}/>
          <p>{percent(take.adjusted_wer)} adjusted WER</p>
          {row.id === 'punct-onset-en' && start != null
            ? <p className={take.dsp.leading_buzz_detected ? 'amber' : 'mint'}>
                {take.dsp.leading_buzz_detected ? 'Buzz before speech' : 'First word'} · {start.toLocaleString('en-US')} ms
              </p>
            : <p className="muted">{take.tag_leak_count} spoken {take.tag_leak_count === 1 ? 'tag' : 'tags'}</p>}
        </div>
      })}
    </div>
    <details className="raw-speech" key={row.id}>
      <summary>Script and transcripts</summary>
      <p><strong>Script</strong> {row.text}</p>
      <p><strong>bulbul:v3</strong> {row.baseline.transcript}</p>
      <p><strong>Latest TTS</strong> {row.latest.transcript}</p>
    </details>
  </div>
}

function Streaming({data}: {data: typeof saved}) {
  const {summary, turns} = data.benchmark2_streaming
  const {latest_rest, latest_http_stream, baseline_ws_stream} = turns[0].transports
  const ws = data.capability_discovery.latest_tts
  const bars = [
    ['REST · Latest TTS', latest_rest.tts_latency_ms],
    ['HTTP Stream · Latest TTS', latest_http_stream.ttfb_playable_ms],
    ['WebSocket · bulbul:v3', baseline_ws_stream!.ttfb_playable_ms],
  ] as const
  const longest = Math.max(...bars.map(([, ms]) => ms))
  return <div className="streaming">
    <h3><Timer/>Time to playable audio</h3>
    <p className="muted">English support call · Excludes the WebSocket handshake</p>
    {bars.map(([label, ms]) => <div className="timing" key={label}>
      <div>{label}<code>{ms.toLocaleString('en-US')} ms</code></div>
      <span className="track"><span style={{width: 100 * ms / longest + '%'}}/></span>
    </div>)}
    {!ws.ws_stream_supported && <p className="amber">Latest TTS · WebSocket error {ws.ws_stream_status_code}</p>}
    <p className="stream-average">
      <strong>−{summary.avg_tts_wait_reduction_pct}%</strong> average wait with HTTP streaming across {summary.paired_latest_turn_count} calls
      <span className="muted"> ({summary.latest_rest_avg_ms.toLocaleString('en-US')} → {summary.latest_stream_avg_playable_ttfb_ms} ms)</span>
    </p>
  </div>
}

function modelCounts(row: Repeat | undefined, key: string) {
  const runs = row?.models?.[key]
  if (runs && Number.isInteger(runs.trials) && runs.trials > 0 &&
    Number.isInteger(runs.failures) && runs.failures >= 0 && runs.failures <= runs.trials) return runs
}

function counts(row?: Repeat) {
  return modelCounts(row, 'Latest TTS')
}

function wilsonLabel(ci?: number[]) {
  if (!ci || ci.length !== 2) return null
  return `[${(100 * ci[0]).toFixed(1)}–${(100 * ci[1]).toFixed(1)}%]`
}

export function RepeatBadge({row}: {row?: Repeat}) {
  const runs = counts(row)
  if (!runs) return null
  return <span className={'badge ' + (runs.failures ? 'review' : '')}>{runs.failures}/{runs.trials} failed</span>
}

export function BugRepeats({bugId, repeats}: {bugId: number; repeats?: RepeatsData | null}) {
  if (!Array.isArray(repeats?.cases)) return null
  const rows = repeats.cases.filter(row => row.bug_id === bugId && counts(row))
  if (!rows.length) return null
  const variants = ['before', 'after', 'words'] as const
  const clips = bugId === 12 ? variants.flatMap(key => {
    const row = rows.find(item => item.id === 'bug12-gujarati-year-' + key)
    const clip = repeats.bug12_clips?.[key]
    const local = savedRepeats.bug12_clips[key]
    if (!row || !clip) return []
    const src = local && local.request_id === clip.request_id ? local.audio_url : clip.audio_url
    return src ? [{key, row, src}] : []
  }) : []
  return <section className="panel notes bug-repeats">
    <h2>50× Repeat Study &amp; Model Baselines</h2>
    <p className="muted">Fresh synthesis per trial · 95% Wilson score intervals · Single script and voice per model.</p>
    <table>
      <thead><tr><th>Trial arm</th><th>Latest TTS</th><th>bulbul:v3</th><th>bulbul:v4-flash</th></tr></thead>
      <tbody>{rows.map(row => {
        const latest = modelCounts(row, 'Latest TTS')!
        const v3 = modelCounts(row, 'bulbul:v3')
        const v4f = modelCounts(row, 'bulbul:v4-flash')
        return <tr key={row.id}>
          <th scope="row">{row.title}</th>
          <td>
            <span className={'badge ' + (latest.failures ? 'review' : '')}>{latest.failures}/{latest.trials}</span>
            {wilsonLabel(latest.wilson_95) && <small className="muted">{wilsonLabel(latest.wilson_95)}</small>}
          </td>
          <td>{v3 ? <><code>{v3.failures}/{v3.trials}</code>{wilsonLabel(v3.wilson_95) && <small className="muted">{wilsonLabel(v3.wilson_95)}</small>}</> : <span className="muted">—</span>}</td>
          <td>{v4f ? <><code>{v4f.failures}/{v4f.trials}</code>{wilsonLabel(v4f.wilson_95) && <small className="muted">{wilsonLabel(v4f.wilson_95)}</small>}</> : <span className="muted">—</span>}</td>
        </tr>
      })}</tbody>
    </table>
    {!!clips.length && <div className="repeat-clips">
      {clips.map(({key, row, src}) => <div key={key}>
        <div className="flex items-center gap-2 flex-wrap"><RepeatBadge row={row}/><strong>{row.title}</strong></div>
        <Recording label={row.title} src={src}/>
      </div>)}
    </div>}
  </section>
}

export function Repeats({repeats}: Pick<Report, 'repeats'>) {
  if (!Array.isArray(repeats?.cases)) return null
  const cases = repeats.cases.filter(counts)
  if (!cases.length) return null
  const variants = ['before', 'after', 'words'] as const
  return <div className="repeat-study">
    <h3>How often did the bug repeat?</h3>
    <p className="muted">Latest TTS · Each count covers one script and voice. An audio check detects buzz. Saaras transcripts flag the other failures.</p>
    <div>{cases.map(row => {
      const variant = variants.find(key => row.id === 'bug12-gujarati-year-' + key)
      const clip = variant && repeats.bug12_clips?.[variant]
      const local = variant && savedRepeats.bug12_clips[variant]
      return <div key={row.id}>
        <a href={'#/bug/' + row.bug_id}><RepeatBadge row={row}/><span>#{row.bug_id} · {row.title}</span></a>
        {clip && <Recording label={row.title} src={local && local.request_id === clip.request_id ? local.audio_url : clip.audio_url}/>}
      </div>
    })}</div>
  </div>
}

export function Benchmark({comparison: data, repeats}: Report) {
  const summary = data.benchmark1_summary
  return <section className="benchmark panel" aria-labelledby="benchmark-title">
    <h2 id="benchmark-title">v3 vs Latest TTS &amp; Streaming Benchmark</h2>
    <p className="muted">Across {summary.scenario_count} scripts, average adjusted WER fell from {percent(summary.baseline_avg_adjusted_wer)} to {percent(summary.latest_avg_adjusted_wer)}.
      {' '}Spoken tags fell from {summary.baseline_total_tag_leaks} to {summary.latest_total_tag_leaks}.</p>
    <div className="benchmark-grid">
      <Audition rows={data.benchmark1_comparisons}/>
      <Streaming data={data}/>
    </div>
    <Repeats repeats={repeats}/>
  </section>
}
