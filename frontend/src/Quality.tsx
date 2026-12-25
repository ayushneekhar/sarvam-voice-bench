import { ShieldCheck, Waypoints } from 'lucide-react'
import { api, type Evaluation, type Similarity } from './data'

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
