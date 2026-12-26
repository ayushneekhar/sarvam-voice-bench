import { AudioQA, CopyButton, Recording } from './Player'
import { verdict, type RoundTrip } from './data'
import { spokenText } from './diff'

export const percent = (n: number) => (100 * n).toFixed(1) + '%'

export function Score({ result }: { result: RoundTrip }) {
  const status = verdict(result)
  return (
    <span className="pills items-center">
      <code>WER {percent(result.wer)}</code>
      <span className={'badge ' + ({fail: 'fail', warn: 'review', pass: '', unknown: 'neutral'})[status]}>
        {result.tag_leaks.length ? 'Tag leak · ' + result.tag_leaks.join(', ') :
          ({fail: 'Fault', warn: 'Review', pass: 'Pass', unknown: 'Unrated'})[status]}
      </span>
    </span>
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
  const details = [
    ['Missed entities', result.missed_entities?.join(', ')],
    ['Lost tags', result.lost_tags?.join(', ')],
    ['Whisper transcript', result.whisper_transcript],
  ].filter(([, value]) => value)
  const report = [
    '## ' + title + (demo ? ' (simulated)' : ''),
    '- Verdict: ' + verdict(result),
    ...details.map(([title, value]) => '- ' + title + ': ' + value),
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
        {!turn && <div>
          <h3>Bulbul script</h3>
          <p>{script}</p>
        </div>}
        <div>
          <h3>Saaras transcript</h3>
          <p>{result.transcript || 'No words detected.'}</p>
        </div>
        {details.map(([label, value]) => <div key={label}>
          <h3>{label}</h3><p>{value}</p>
        </div>)}
        {!!result.bug_ids?.length && <div className="pills">{result.bug_ids.map(id =>
          <a key={id} href={'#/bug/' + id} className="amber">Bug #{id} ↗</a>)}</div>}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {clip && <Recording src={clip} label={demo ? 'Sample recording' : title} regions={result.postflight?.regions} />}
        {(turn || result.postflight) && <AudioQA qa={result.postflight} />}
        <CopyButton
          visible
          label={turn ? 'Copy Turn Bug Report' : 'Copy Reproducible Bug Report'}
          value={report}
        />
      </div>
    </div>
  )
}
