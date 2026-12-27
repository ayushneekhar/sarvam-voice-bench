import { useState } from 'react'
import { Headphones, Shield, X } from 'lucide-react'
import { useArchive } from './archive'
import { AudioQA, Recording } from './Player'
import type { Examples, Region, SavedExamples } from './evidence'
import type { preflight } from './shield'
import saved from './saved/examples.json'

const traps = [
  ['Markdown', '## Welcome\n- **Listen** to me. _Please_.'],
  ['Closing tag', '[LAUGH] That was close. [/LAUGH]'],
  ['Unknown tag', '<calm> Welcome back, please take a seat. [GASP] The lights went out.'],
  ['Native numerals', '૨૦૨૬'],
  ['SSML', '<break time="1s"/>Wait for it.'],
]

const none: Region[] = []
function Pairs() {
  const data = useArchive<Examples | SavedExamples>('shield/examples', saved,
    d => 'examples' in d ? !!d.examples.length : !!d.pairs?.length)
  const pairs: Omit<Examples['pairs'][number], 'fixes'>[] = 'pairs' in data ? data.pairs : data.examples.map(({id,title,before,after}) => ({
    id, label: title, before_text: before.script, after_text: after.script,
    before_wer: before.wer, after_wer: after.wer,
    before_audio_url: before.audio_url, after_audio_url: after.audio_url,
    before_qa: before.postflight, after_qa: after.postflight,
    before_regions: before.waveform_regions, after_regions: after.postflight?.regions,
  }))
  const [selection, select] = useState(0)
  const pair = pairs[selection] ?? pairs[0]
  if (!pair) return <p>Saved pairs unavailable.</p>
  const local = saved.pairs.find(p => p.id === pair.id && p.before_text === pair.before_text && p.after_text === pair.after_text)
  return <div>
    <div className="filters">{pairs.map((p,i) => <button key={p.id} aria-pressed={p === pair} onClick={() => select(i)}>{p.label} <span className="drop"><s>{(100*p.before_wer).toFixed(1)}%</s> → {(100*p.after_wer).toFixed(0)}%</span></button>)}</div>
    <div className="pairs">
      {(['before', 'after'] as const).map(side => <div key={side}>
        <h3 className={side}>{side === 'before' ? 'Before' : 'After'} · <strong>{(100*pair[side === 'before' ? 'before_wer' : 'after_wer']).toFixed(1)}% WER</strong></h3>
        <p>{side === 'before' ? pair.before_text : pair.after_text}</p>
        <Recording label={side} regions={pair[side === 'before' ? 'before_regions' : 'after_regions'] ?? none} src={side === 'before' ? pair.before_audio_url || local?.before_audio_url : pair.after_audio_url || local?.after_audio_url}/>
        {pair[side === 'before' ? 'before_qa' : 'after_qa'] && <AudioQA qa={pair[side === 'before' ? 'before_qa' : 'after_qa']}/>}
      </div>)}
    </div>
  </div>
}

export function Preflight({raw, result, apply, enabled, toggle}: {
  raw: string
  result: ReturnType<typeof preflight>
  apply: (value:string) => void
  enabled: boolean
  toggle: () => void
}) {
  const [compare, show] = useState(false)
  const {cleaned: text, fixes, warnings, elapsed_ms: ms} = result
  return <section className="preflight">
    <div className="flex flex-wrap gap-2 items-center">
      <button className="quiet" aria-pressed={enabled} onClick={toggle}><Shield/>Preflight {enabled ? 'ON' : 'OFF'} <span className="toggle"/></button>
      <code>{fixes.length} {fixes.length === 1 ? 'fix' : 'fixes'} · {ms < 0.01 ? '<0.01' : ms.toFixed(2)} ms</code>
      <button className="quiet ml-auto" aria-expanded={compare} onClick={() => show(!compare)}>
        {compare ? <X/> : <Headphones/>} Hear before / after
      </button>
    </div>
    <div className="filters"><span className="muted">Try a trap</span>
      {traps.map(([label, value]) => <button key={label} onClick={() => apply(value)}>{label}</button>)}
    </div>
    {fixes.length > 0 && <div className="shield-diff">
      <div>
        <p>− {raw}</p><p>+ {text || 'No speech left'}</p>
      </div>
      <button className="secondary compact" onClick={() => apply(text)}>Apply</button>
    </div>}
    {fixes.map((fix, i) => fix.rule === 'normalized_native_numerals' &&
      <p key={i}>Normalized {fix.before} → {fix.after}</p>)}
    {!enabled && <p className="amber">Shield off · The original script will be sent.</p>}
    {warnings.map((w,i) => <p key={i} className="amber">{w.message}</p>)}
    {compare && <><h3>Shield before and after · Postflight checks the audio · Free replay</h3><Pairs/></>}
  </section>
}
