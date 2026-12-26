import { useState } from 'react'
import { CircleCheck, TriangleAlert } from 'lucide-react'
import { CopyButton } from './Player'
import { Highlight } from './Studio'
import type { RoundTrip } from './data'
import { spokenText } from './diff'

export const percent = (n: number) => (100 * n).toFixed(1) + '%'

export function Score({ result }: { result: RoundTrip }) {
  const leaks = result.tag_leaks
  return (
    <span className="pills items-center">
      <code>WER {percent(result.wer)}</code>
      {leaks.length ? (
        <span className="badge fail">
          <TriangleAlert />
          Tag leak · {leaks.join(', ')}
        </span>
      ) : (
        <span className="badge">
          <CircleCheck />
          No leak flagged
        </span>
      )}
    </span>
  )
}

function Recording({ src, demo }: { src: string; demo: boolean }) {
  const [failed, setFailed] = useState(false)
  return failed ? (
    <p className="muted">Recording unavailable.</p>
  ) : (
    <audio
      controls
      preload="none"
      src={src}
      aria-label={demo ? 'Sample recording' : 'Bulbul recording'}
      onError={() => setFailed(true)}
      onPlay={(e) => {
        for (const player of document.querySelectorAll('audio'))
          if (player !== e.currentTarget) player.pause()
      }}
    />
  )
}

const block = (value: string) => value.replace(/^/gm, '    ')

export function Evidence({
  result,
  script,
  language,
  clip,
  request,
  demo,
  title,
  context,
  turn = false,
}: {
  result: RoundTrip
  script: string
  language: string
  clip?: string
  request?: string
  demo: boolean
  title: string
  context: string
  turn?: boolean
}) {
  const report = [
    '## ' + title + (demo ? ' (simulated)' : ''),
    '- Language: ' + language,
    ...(result.speaker ? ['- Voice: ' + result.speaker] : []),
    '- Request ID: ' + (request || 'Unavailable'),
    '- WER: ' + percent(result.wer),
    '- Leaked tags: ' + (result.tag_leaks.map((tag) => '`' + tag + '`').join(', ') || 'None'),
    '- Clip: ' +
      (clip
        ? new URL(clip, location.href).href + (demo ? ' (fixed English sample)' : '')
        : 'Unavailable'),
    '',
    '### Reproduction',
    '',
    block(context),
    '',
    '### Bulbul script',
    '',
    block(script),
    '',
    '### Expected speech',
    '',
    block(result.expected_text ?? spokenText(script)),
    '',
    '### Actual (Saaras transcript)',
    '',
    block(result.transcript || '[empty]'),
  ].join('\n')

  return (
    <div className="evidence">
      <div className="evidence-text">
        <div>
          <h3>Bulbul script</h3>
          <p>
            <Highlight text={script} />
          </p>
        </div>
        <div>
          <h3>Saaras transcript</h3>
          <p>{result.transcript || 'No words detected.'}</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {clip && <Recording key={clip} src={clip} demo={demo} />}
        <CopyButton
          visible
          label={turn ? 'Copy Turn Bug Report' : 'Copy Reproducible Bug Report'}
          value={report}
        />
      </div>
    </div>
  )
}
