import { example, fallback, sampleClip, type BenchmarkRun, type Script } from './data'
import { compare, words } from './diff'

export function simulate(script: Script, index = -1): BenchmarkRun {
  const expected = script.text
    .replace(/<[^>]*>|\[[^\]]*\]/g, ' ')
    .trim()
    .replace(/\s+/g, ' ')
  const leaked = index === 3
  const transcript = leaked
    ? 'SIGH ' + expected
    : index % 2 === 0
      ? words(expected).slice(1).join(' ')
      : expected
  const id = 'demo_' + (index < 0 ? Date.now().toString(36) : '8b7af24' + index)
  return {
    ...script,
    id,
    request_id: id,
    created_at: new Date(Date.now() - (index + 1) * 185000).toISOString(),
    raw_text: script.text,
    expected_text: expected,
    asr_transcript: transcript,
    wer: compare(words(expected), words(transcript)).rate,
    cer: compare([...expected], [...transcript]).rate,
    leaked_tags: leaked ? ['[SIGH]'] : [],
    tag_leak_detected: leaked,
    tts_latency_ms: 348 + (index + 1) * 23,
    asr_latency_ms: 210 + index * 13,
    warnings: leaked ? ['The sound tag may have been spoken.'] : [],
    audio_url: script.text === example ? sampleClip.src : null,
  }
}
export const demoRuns = () => fallback.presets.map(simulate)
