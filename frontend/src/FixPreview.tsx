import { ChevronDown, Shield } from 'lucide-react'
import { compareExact } from './diff'
import { gujaratiYearHint, preflight } from './shield'

// Preserve spacing and punctuation, including tags touching the spoken text.
const tokens = (text: string) =>
  text.match(/<[^<>]+>|\[[^\]]+\]|\p{Nd}+|[\p{L}\p{M}]+|\s+|./gu) ?? []

function highlight(parts: string[], edits: Set<number>) {
  return parts.map((part, i) => edits.has(i) && part.trim() ? <mark key={i}>{part}</mark> : part)
}

export function FixPreview({script, language}: {script: string; language: string}) {
  const {cleaned, changed, warnings} = preflight(script, language)
  const before = tokens(script)
  const after = tokens(cleaned)
  const {removed, added} = compareExact(before, after)
  const codes = warnings.some(w => w.rule === 'order_code')
  const yearHint = gujaratiYearHint(script, cleaned)
  return <details className="fix-preview">
    <summary><Shield/>See Preflight Fix<ChevronDown/></summary>
    <div className="contrast">
      <div><h3>Original</h3><p>{highlight(before, removed)}</p></div>
      <div><h3>After Shield</h3><p>{cleaned ? highlight(after, added) : 'No speech left'}</p></div>
    </div>
    {codes && <p className="amber">Shield leaves codes unchanged. Check each letter in the audio or show the code on screen.</p>}
    {yearHint && <p className="amber">{yearHint}</p>}
    {!changed && !codes && <p className="muted">No automatic changes.</p>}
  </details>
}
