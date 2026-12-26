import type { AudioChecks, Status } from './evidence'
export interface Script {
  text: string
  language_code: string
  speaker: string
  preset_id: string | null
}
export interface Preset extends Script {
  name: string
  language: string
}
export interface Choice {
  value: string
  label: string
  defaultSpeaker?: string
}
export interface Catalog {
  languages: Choice[]
  voices: Choice[]
  emotion_tags: string[]
  sound_tags: string[]
  presets: Preset[]
}
export interface Clip extends AudioChecks {
  id: string
  request_id: string
  warnings: string[]
  latency_ms: number
  src: string
  demo?: boolean
}
export interface Synthesis extends Omit<Clip, 'src'> {
  audio_base64: string
  mime_type: string
  char_count: number
}
export interface BenchmarkRun extends EvidenceStatus, Omit<Script, 'text'> {
  id: string
  created_at: string
  suite?: 'benchmark' | 'probe' | 'community'
  adjusted_wer?: number
  raw_text: string
  expected_text: string
  asr_transcript: string
  wer: number
  cer: number
  tag_leak_detected: boolean
  leaked_tags: string[]
  tts_latency_ms: number
  asr_latency_ms: number
  warnings: string[]
  request_id: string
  audio_url: string | null
}
export interface Benchmarks {
  featured_leak_run?: BenchmarkRun | null
  suite_counts?: Record<NonNullable<BenchmarkRun['suite']>, number>
  all_summary?: Benchmarks['summary']
  runs: BenchmarkRun[]
  summary: {
    total_runs: number
    avg_wer: number
    avg_cer: number
    tag_leak_rate: number
    avg_tts_latency_ms: number
    by_language: Record<string, { avg_wer: number }>
  }
}
export interface Translation {
  text: string
  source_language_code: string
  target_language_code: string
}
export interface Direction {
  text: string
  language_code: string
}
export interface Dictation {
  text: string
  transcript: string
  language_code: string | null
}
export interface ExtractedDocument {
  parts: string[]
  page_count: number
  language_code: string | null
}
export interface Analysis {
  summary: string
  causes: string[]
  tag_notes: string
  suggested_script: string
}
export interface Evaluation {
  verdict: 'pass' | 'review' | 'fail'
  checks: {
    id: string
    label: string
    probability: number
    verdict: 'pass' | 'review' | 'fail'
  }[]
  latency_ms: number
}
export interface Similarity {
  model: string
  similarity: number
}
export const judgeModels = ['gemma4', 'qwen38-27b', 'deepseekv4.1-flash-1214'] as const
export type JudgeModel = (typeof judgeModels)[number]
export interface Verdict {
  model: string
  category: string
  severity: 'none' | 'low' | 'medium' | 'high'
  reason: string
  latency_ms: number
}
export interface Comparison {
  agree: boolean
  primary: Verdict
  second_opinion: Verdict
}
export interface Audit {
  generated_at: string
  evidence_date: string
  verdict: 'healthy' | 'attention'
  headline: string
  baseline: { languages: number; avg_wer: number; runs_with_leaks: number }
  tag_leaks: { runs_checked: number; runs_with_leaks: number; tags_leaked: number }
  recent: { hours: number; runs: number; runs_with_leaks: number }
  open_high_severity_bugs: {
    number: number
    product: string
    title: string
    workaround: string
    request_ids: string[]
  }[]
  recommended_checks: { probe_id: string; bug_number: number; clip_url: string | null }[]
}
export interface Dub {
  id: string
  status: 'running' | 'completed' | 'failed'
  progress: number
  step: string
  audio_url: string | null
}
export interface Health {
  ok: boolean
  model_configured: boolean
  api_key_configured: boolean
}

const langs: Record<string, string> = {
  en: 'English (India)',
  hi: 'Hindi',
  ta: 'Tamil',
  bn: 'Bengali',
  te: 'Telugu',
  mr: 'Marathi',
  gu: 'Gujarati',
  kn: 'Kannada',
  ml: 'Malayalam',
  pa: 'Punjabi',
  od: 'Odia',
}
export const languageName = (code: string) => langs[code.split('-')[0]] ?? code
export const titleCase = (name: string) =>
  name
    .split('_')
    .filter((part, i) => i !== 1 || !langs[part])
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' · ')
export const example =
  "<happy> Guess what? We finally got the tickets to Mumbai!\n[LAUGH] I still can't believe it.\n<whisper> Don't tell Amma. It's a surprise."

const samples = [
  [
    'hi',
    'Hindi',
    'The first rain',
    'priya',
    '<happy> देखो, बारिश शुरू हो गई! [LAUGH] चलो, आज छत पर चाय पीते हैं।',
  ],
  [
    'hi',
    'Hinglish',
    'On the way',
    'rahul',
    '<happy> यार, guess what? हमारा road trip finally हो रहा है! [LAUGH] Bags pack कर लो।',
  ],
  [
    'ta',
    'Tamil',
    'A quiet surprise',
    'kavya',
    '<whisper> சத்தம் போடாதே. அம்மா வராங்க. <happy> இனிய பிறந்தநாள் வாழ்த்துகள்!',
  ],
  [
    'bn',
    'Bengali',
    'Back home',
    'shreya',
    '[SIGH] কত দিন পর বাড়ি ফিরলাম। <happy> আজ সবাই মিলে গল্প করব!',
  ],
  ['te', 'Telugu', 'Match day', 'arjun', '<happy> చివరి బంతికి సిక్స్! [LAUGH] మనమే గెలిచాం!'],
  ['mr', 'Marathi', 'The last train', 'priya', '<sad> शेवटची ट्रेन चुकली. [SIGH] आता घरी कसं जायचं?'],
  ['en', 'English-IN', 'Tickets to Mumbai', 'aditya', example],
]
export const fallback: Catalog = {
  languages: Object.entries(langs).map(([code, label]) => ({ value: code + '-IN', label })),
  voices: ['aditya', 'priya', 'rahul', 'kavya', 'shreya', 'arjun'].map((value) => ({
    value,
    label: titleCase(value),
  })),
  emotion_tags: ['<happy>', '<sad>', '<angry>', '<whisper>', '<fear>', '<shout>'],
  sound_tags: ['[LAUGH]', '[SIGH]', '[COUGH]', '[CRY]'],
  presets: samples.map(([code, language, name, speaker, text]) => ({
    language,
    name,
    text,
    speaker,
    language_code: code + '-IN',
    preset_id: language.toLowerCase(),
  })),
}

interface CatalogResponse {
  voices: { id: string; name: string; label: string }[]
  languages: { code: string; name: string; native_name: string; default_speaker: string }[]
  emotion_tags: string[]
  sound_tags: string[]
  presets: {
    id: string
    title: string
    category: string
    language_code: string
    speaker: string
    text: string
  }[]
}

export async function catalog(): Promise<Catalog> {
  const data = await api<CatalogResponse>('catalog')
  const voices = data.voices.map((v) => ({
    value: v.id,
    label: titleCase(v.label || v.name || v.id),
  }))
  const languages = data.languages.map((l) => ({
    value: l.code,
    label: l.name,
    defaultSpeaker: l.default_speaker,
  }))
  if (!voices.length || !languages.length) throw Error()
  const presets: Preset[] = data.presets.map((p) => {
    const language = /hinglish/i.test([p.title, p.id, p.category].join(' '))
      ? 'Hinglish'
      : p.language_code === 'en-IN'
        ? 'English-IN'
        : languageName(p.language_code)
    return {
      name: p.title,
      language,
      speaker: p.speaker,
      text: p.text,
      language_code: p.language_code,
      preset_id: p.id,
    }
  })
  for (const sample of fallback.presets) {
    const lang = languages.find((l) => l.value === sample.language_code)
    if (lang && !presets.some((p) => p.language === sample.language)) {
      presets.push({ ...sample, speaker: lang.defaultSpeaker || voices[0].value, preset_id: null })
    }
  }
  return {
    voices,
    languages,
    emotion_tags: data.emotion_tags,
    sound_tags: data.sound_tags,
    presets,
  }
}

export class ApiError extends Error {
  // `detail` is the server's own sentence. It has already removed secrets from it.
  constructor(
    message: string,
    readonly detail = '',
  ) {
    super(message)
  }
}
export const reason = (error: unknown) =>
  (error instanceof ApiError && error.detail) || 'The request failed. Please try again.'

// Older deployments expose the matrix but no dossier or Shield. Discover optional
// routes once, so the fallback never needs to probe missing URLs on those servers.
let schema: Promise<Record<string, unknown> | undefined> | undefined
export async function supported(path: string) {
  schema ??= fetch('/openapi.json', {signal: AbortSignal.timeout(3000)})
    .then(r => r.json()).then(data => data.paths).catch(() => undefined)
  const paths = await schema
  return !paths || Object.hasOwn(paths, '/api/' + path)
}

export async function api<T>(path: string, body?: object): Promise<T> {
  if (['findings/bugs','findings/languages','shield/examples','voice-agent/seeded'].includes(path) && !await supported(path)) throw new ApiError('404')
  const form = body instanceof FormData
  const response = await fetch('/api/' + path, {
    signal: AbortSignal.timeout(body ? 90000 : 8000),
    ...(body && {
      method: 'POST',
      headers: form ? undefined : { 'Content-Type': 'application/json' },
      body: form ? body : JSON.stringify(body),
    }),
  })
  if (!response.ok) {
    // Only expose known field names and the server's own sentences.
    const error = await response.json().catch(() => null)
    const detail = error?.detail
    const field = Array.isArray(detail) ? detail[0]?.loc?.at(-1) : undefined
    const invalid = ['text', 'language_code', 'speaker', 'preset_id'].includes(field) ? field : ''
    throw new ApiError(invalid || String(response.status), typeof detail === 'string' ? detail : '')
  }
  return response.json()
}

export const sampleClip: Clip = {
  id: 'sample',
  request_id: 'demo_8b7af241',
  src: '/sample.mp3',
  // Postflight measured on the fixed sample decoded to mono 24 kHz PCM.
  postflight: {
    status: 'warn', peak_dbfs: -9.75, clipped_samples: 0, dead_air_gaps: 2,
    regions: [
      {start_s:5.98,end_s:6.68,label:'700 ms gap',kind:'dead_air'},
      {start_s:6.97,end_s:8.32,label:'1350 ms gap',kind:'dead_air'},
    ],
  },
  latency_ms: 0,
  warnings: [],
  demo: true,
}
export function clipFor(run: BenchmarkRun, demo: boolean): Clip {
  return {
    id: run.id,
    request_id: run.request_id,
    src: run.audio_url || (demo ? '' : '/api/clips/' + encodeURIComponent(run.id) + '.wav'),
    latency_ms: run.tts_latency_ms,
    warnings: run.warnings,
    postflight: run.postflight,
    demo,
  }
}

export function summarize(runs: BenchmarkRun[]): Benchmarks {
  const average = (values: number[]) =>
    values.reduce((total, n) => total + n, 0) / (values.length || 1)
  const groups = Object.groupBy(runs, (run) => run.language_code)
  return {
    runs,
    summary: {
      total_runs: runs.length,
      avg_wer: average(runs.map((r) => r.wer)),
      avg_cer: average(runs.map((r) => r.cer)),
      tag_leak_rate: average(runs.map((r) => Number(r.tag_leak_detected))),
      avg_tts_latency_ms: average(runs.map((r) => r.tts_latency_ms)),
      by_language: Object.fromEntries(
        Object.entries(groups).map(([code, group]) => [
          code,
          { avg_wer: average(group!.map((r) => r.wer)) },
        ]),
      ),
    },
  }
}

export interface Persona {
  id: string
  name: string
  role: string
  language: string
  system_prompt_summary: string
  sample_prompts: string[]
}

export interface TurnRequest {
  shield?: boolean
  persona_id: string
  language: string
  message: string
  history: { role: 'user' | 'assistant'; text: string }[]
}

interface EvidenceStatus extends AudioChecks {
  status?: Status
  missed_entities?: string[]
  lost_tags?: string[]
  whisper_transcript?: string | null
  warnings?: string[]
  bug_ids?: number[]
  high_severity_bug?: boolean
}

export function verdict(r: EvidenceStatus & { wer: number; tag_leaks?: string[]; tag_leak_detected?: boolean }): Status | 'unknown' {
  if (r.status === 'fail' || r.high_severity_bug || r.tag_leak_detected || r.tag_leaks?.length ||
      r.missed_entities?.length || r.lost_tags?.length || r.postflight?.status === 'fail') return 'fail'
  if (r.status === 'warn' || r.warnings?.length || r.bug_ids?.length ||
      r.postflight?.status === 'warn' || r.shield_result?.warnings?.length) return 'warn'
  if (r.status === 'pass') return 'pass'
  return r.wer > 0 ? 'warn' : 'unknown'
}

export interface RoundTrip extends EvidenceStatus {
  expected_text?: string
  speaker?: string
  transcript: string
  wer: number
  tag_leaks: string[]
}

export interface AgentReply extends RoundTrip {
  llm_raw?: string
  shield_removed?: string[]
  spoken_script?: string
  reply_script: string
  audio_url: string
  latencies_ms: Record<'llm' | 'tts' | 'asr' | 'total', number>
  request_ids?: Record<string, string | null>
  engine?: 'pipeline' | 'hosted'
  dropped_tags?: string[]
}

export interface ProbeCase extends RoundTrip {
  id: string
  category: string
  language: string
  script: string
  note: string
  clip_url?: string
  request_id?: string
}

export interface ProbeSuite {
  day?: number
  findings?: SavedFinding[]
  id: string
  title: string
  summary: string
  metrics: { avg_wer: number; leak_count: number; avg_tts_ms: number }
  cases: ProbeCase[]
}

// The pipeline API exposes the persona's stress focus and uses chat-style history.
interface PipelinePersona {
  id: string
  name: string
  stress_focus: string
  description: string
  language_code: string
  sample_messages: string[]
}

export async function agentCatalog() {
  const { personas, engines } = await api<{
    personas: (Persona | PipelinePersona)[]
    engines?: { hosted: boolean }
  }>('voice-agent/personas')
  if (!personas?.length) throw Error()
  return {
    hosted: !!engines?.hosted,
    pipeline: 'sample_messages' in personas[0],
    personas: personas.map((p): Persona =>
      'sample_prompts' in p
        ? p
        : {
            id: p.id,
            name: p.name,
            role: titleCase(p.stress_focus),
            language: p.language_code,
            sample_prompts: p.sample_messages,
            system_prompt_summary: p.description,
          },
    ),
  }
}

export function agentTurn(request: TurnRequest, pipeline: boolean, hosted: boolean) {
  const body = pipeline
    ? {
        ...request,
        engine: hosted ? 'hosted' : 'pipeline',
        history: request.history.map(({ role, text }) => ({ role, content: text })),
      }
    : request
  return api<AgentReply>('voice-agent/turn', body)
}

interface SavedFinding {
  number?: number
  severity?: string
  category: string
  title: string
  expected: string
  actual: string
  workaround: string
  probes: string[]
}

interface SavedMatrix {
  categories: {
    id: string
    day: number
    title: string
    description: string
    summary: { avg_wer: number }
    runs: (RoundTrip & {
      probe_id: string
      title: string
      language_code: string
      script: string
      request_id: string
      audio_url: string | null
      tts_latency_ms: number
      warnings: string[]
      note?: string
    })[]
  }[]
  findings: SavedFinding[]
}

// Both the compact suite response and the saved evidence archive feed the same view.
export async function probeSuites(): Promise<ProbeSuite[]> {
  let data: { suites: ProbeSuite[] } | SavedMatrix
  try {
    data = await api<{ suites: ProbeSuite[] } | SavedMatrix>('findings/matrix')
    if ('categories' in data && !data.categories.length) throw Error()
    if ('categories' in data && !await supported('findings/bugs')) {
      // Keep recordings from a pre-upgrade server, supplementing its smaller matrix.
      const archive = (await import('./saved/matrix.json')).default as SavedMatrix
      const audio = new Map(data.categories.flatMap(c => c.runs.map(r => [r.request_id, r.audio_url] as const)))
      data = {...archive, categories: archive.categories.map(c => ({...c, runs: c.runs.map(r => ({
        ...r, audio_url: audio.get(r.request_id) || r.audio_url,
      }))}))}
    }
  } catch {
    data = (await import('./saved/matrix.json')).default as SavedMatrix
  }
  if ('suites' in data) return data.suites.map(suite => ({
    ...suite,
    cases: suite.cases.map(c => {
      const links = suite.findings?.filter(f => f.probes.includes(c.id)) ?? []
      return {...c, bug_ids: c.bug_ids ?? links.flatMap(f => f.number ? [f.number] : []),
        high_severity_bug: c.high_severity_bug || links.some(f => f.severity === 'high')}
    }),
  }))
  return data.categories
    .sort((a, b) => b.day - a.day)
    .map((category) => {
      const { id, day, title, description, runs, summary } = category
      return {
        id,
        day,
        title,
        summary: description,
        findings: data.findings.filter(
          (f) => f.category === id || runs.some((run) => f.probes.includes(run.probe_id)),
        ),
        metrics: {
          avg_wer: summary.avg_wer,
          avg_tts_ms: runs.reduce((sum, run) => sum + run.tts_latency_ms, 0) / (runs.length || 1),
          leak_count: runs.reduce((sum, run) => sum + run.tag_leaks.length, 0),
        },
        cases: runs.map((run) => ({
          ...run,
          high_severity_bug: data.findings.some(f => f.severity === 'high' && f.probes.includes(run.probe_id)),
          bug_ids: data.findings.flatMap((f) => f.number && f.probes.includes(run.probe_id) ? [f.number] : []),
          id: run.probe_id,
          category: run.title,
          language: run.language_code,
          note: [run.note, ...run.warnings].filter(Boolean).join(' · '),
          clip_url: run.audio_url ?? undefined,
        })),
      }
    })
}
