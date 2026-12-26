import { CircleCheck, ShieldCheck, TriangleAlert, Waypoints } from 'lucide-react'
import { api, type Comparison, type Evaluation, type Similarity } from './data'

export interface Meaning {
  gate?: Evaluation
  similarity?: Similarity
}

/** Prism and Token Factory side by side. One answer is worth showing if the other fails. */
export async function compareMeaning(
  gate: Promise<Evaluation>,
  text: string,
  other: string,
): Promise<Meaning> {
  const [judged, compared] = await Promise.allSettled([
    gate,
    api<Similarity>('semantic-similarity', { text, other }),
  ])
  if (judged.status === 'rejected' && compared.status === 'rejected') throw judged.reason
  return {
    gate: judged.status === 'fulfilled' ? judged.value : undefined,
    similarity: compared.status === 'fulfilled' ? compared.value : undefined,
  }
}

export function QualityPills({ gate, similarity }: Meaning) {
  return (
    <span className="pills">
      {gate?.checks.map((check) => (
        <span
          key={check.id}
          className={'badge ' + check.verdict}
          title={'Sarvam Prism: probability that the answer is yes · ' + gate.latency_ms + ' ms'}
        >
          <ShieldCheck />
          {check.label} {Math.round(check.probability * 100)}%
        </span>
      ))}
      {similarity && (
        <span
          className="badge neutral"
          title={
            'Token Factory, ' +
            similarity.model +
            ': cosine similarity. Unrelated sentences score about 0.70.'
          }
        >
          <Waypoints />
          Similarity {similarity.similarity.toFixed(3)}
        </span>
      )}
    </span>
  )
}

const severities = { none: '', low: 'neutral', medium: 'review', high: 'fail' }
const phrase = (category: string) =>
  category === 'none'
    ? 'No problem'
    : category === 'asr_error'
      ? 'ASR error'
      : category.charAt(0).toUpperCase() + category.slice(1).replaceAll('_', ' ')

/** Two models judged the same run without seeing each other. */
export function SecondOpinion({ result, demo }: { result: Comparison; demo: boolean }) {
  const { agree, primary, second_opinion } = result
  return (
    <div className="diagnosis" role="status" id="second-opinion">
      <h3 className="flex flex-wrap items-center gap-2">
        Second opinion, by Token Factory{demo && ' (simulated)'}
        <span className={'badge ' + (agree ? '' : 'review')}>
          {agree ? <CircleCheck /> : <TriangleAlert />}
          {agree ? 'Agree' : 'Disagree'}
        </span>
      </h3>
      <div className="verdicts">
        {[primary, second_opinion].map((v) => (
          <div key={v.model}>
            <strong>{v.model === 'sarvam-105b' ? 'Sarvam 105B' : v.model}</strong>
            <span className="pills">
              <span className={'badge ' + severities[v.severity]}>{phrase(v.category)}</span>
              {v.severity !== 'none' && (
                <span className="badge neutral">Severity: {v.severity}</span>
              )}
            </span>
            <p>{v.reason}</p>
            {!demo && <code className="muted">{(v.latency_ms / 1000).toFixed(1)} s</code>}
          </div>
        ))}
      </div>
      {!agree && <p className="muted">The models name different causes. Listen to the clip.</p>}
    </div>
  )
}
