export type Severity = 'high' | 'medium' | 'low'
export type Status = 'fail' | 'warn' | 'pass'
export interface Region {
  start_s: number
  end_s: number
  label: string
  kind: 'buzz' | 'dead_air' | 'clip' | 'leak'
}
export interface Postflight {
  status: Status | 'ok'
  peak_dbfs: number | null
  clipped_samples: number
  dead_air_gaps: number | {start_s: number;end_s: number;duration_ms: number}[]
  regions: Region[]
}
export interface Fix {
  rule: string
  before: string
  after: string
}
export interface AudioChecks {
  shield_result?: ShieldResult | null
  postflight?: Postflight | null
}
export interface Bug {
  id: number
  title: string
  severity: Severity
  products: string[]
  clip_count_label: string
  shield_coverage: 'fixes' | 'warns' | 'postflight' | 'unfixable'
  source_suite: string
  summary: string
  expected: string
  actual: string
  audio_url: string | null
  request_ids: string[]
  workaround: string
  suggested_fix: string
  waveform_regions: Region[]
  disagreement_chain?: { stage: string; output: string; status: 'ok' | 'fail' | 'warn'; note?: string }[]
  clip_duration_s?: number | null
  expected_text?: string
  main_probe_id?: string
  script?: string
  transcript?: string
  wer?: number
  evidence_clips?: {probe_id: string; request_id?: string; script: string; transcript: string; wer: number}[]
}
export interface Dossier {
  summary: Record<'total_bugs' | Severity | 'products_count', number> & {
    total_clips: number | string
    what_held_up: string[]
  }
  hero_bug_ids: number[]
  bugs: Bug[]
}
export interface TestCell {
  status: string
  wer?: number | null
  leaks?: number
  note?: string
}
export interface Languages {
  languages: (Record<'baseline' | 'expressive_tags' | 'native_numerals', TestCell> & {
    code: string
    name: string
  })[]
}
export interface Examples {
  pairs: {
    id: string
    label: string
    before_text: string
    after_text: string
    before_audio_url: string | null
    after_audio_url: string | null
    before_wer: number
    after_wer: number
    before_qa?: Postflight | null
    after_qa?: Postflight | null
    before_regions?: Region[]
    after_regions?: Region[]
    fixes: Fix[]
  }[]
}
export interface Seed {
  persona_id: string
  language: string
  note?: string
  turns: (AudioChecks & {
    user?: string
    message?: string
    llm_raw?: string
    shield_removed?: string[]
    dropped_tags?: string[]
    spoken_script?: string
    reply_script?: string
    audio_url: string | null
    transcript: string
    wer: number
    tag_leaks: string[]
    latencies_ms: Record<'llm' | 'tts' | 'asr' | 'total', number>
  })[]
}
export interface ShieldResult {
  original: string
  cleaned: string
  changed: boolean
  elapsed_ms: number
  fixes: Fix[]
  warnings: { rule: string; message: string }[]
}

interface Take {
  script: string
  audio_url: string | null
  wer: number
  waveform_regions?: Region[]
  postflight?: Postflight | null
}
export interface SavedExamples {
  examples: {
    id: string
    title: string
    before: Take
    after: Take
    shield_result: ShieldResult
  }[]
}
