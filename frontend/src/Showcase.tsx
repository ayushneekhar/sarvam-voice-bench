import { ArrowUpRight, FlaskConical, LoaderCircle } from 'lucide-react'
import { Highlight, type Execute } from './Studio'
import { titleCase, type Preset } from './data'

export function Showcase({
  presets,
  load,
  execute,
  pending,
}: {
  presets: Preset[]
  load: (p: Preset) => void
  execute: Execute
  pending?: string
}) {
  return (
    <div className="presets">
      {[...presets]
        .sort(
          (a, b) =>
            Number(b.preset_id === 'en-leak-probe') - Number(a.preset_id === 'en-leak-probe'),
        )
        .map((p, i) => (
          <article key={i} className="panel preset">
            <div className="flex justify-between gap-2 items-center">
              <span className="label">{p.language}</span>
              <svg width="100" height="28" aria-hidden="true">
                {Array.from({ length: 25 }, (_, n) => {
                  const h =
                    2 + 22 * Math.abs(Math.sin((i + 2) * n * 0.071) * Math.cos(3 * i + n * 0.4))
                  return <rect x={4 * n} y={14 - h / 2} height={h} width="2" rx="1" key={n} />
                })}
              </svg>
            </div>
            <h2>{p.name}</h2>
            <span className="muted">
              {titleCase(p.speaker)} · {p.language_code}
            </span>
            <p>
              <Highlight text={p.text} />
            </p>
            <div className="flex gap-2 flex-wrap">
              <button className="secondary" onClick={() => load(p)}>
                Load in Studio <ArrowUpRight />
              </button>
              <button
                className="quiet"
                disabled={!!pending}
                onClick={() => execute('stress-test', p)}
              >
                {pending === p.text ? <LoaderCircle className="animate-spin" /> : <FlaskConical />}
                Run Stress Test
              </button>
            </div>
          </article>
        ))}
    </div>
  )
}
