import { useEffect, useRef, useState } from 'react'
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  FileText,
  Languages,
  LoaderCircle,
  Mic,
  ShieldCheck,
  Sparkles,
  Square,
  Undo2,
  Upload,
} from 'lucide-react'
import {
  api,
  languageName,
  reason,
  type Catalog,
  type Dictation,
  type Direction,
  type Evaluation,
  type ExtractedDocument,
  type Script,
  type Translation,
} from './data'
import { demoDictation, demoDirection, demoDocument, demoGate, demoTranslation } from './demo'
import { compareMeaning, QualityPills, type Meaning } from './Quality'

const LIMIT = 500
const MAX_UPLOAD = 10 * 1024 * 1024
// Dictate accepts 30 seconds.
const MAX_SECONDS = 28

type Tool = 'direct' | 'translate' | 'dictate' | 'document' | 'gate'
interface Loaded {
  label: string
  text: string
  before: Script
  source?: string // what this text is a translation of
  parts?: string[]
  part?: number
}

export function ScriptTools({
  catalog,
  script,
  change,
  live,
  blocked,
}: {
  catalog: Catalog
  script: Script
  change: (script: Script) => void
  live: boolean
  blocked: boolean
}) {
  const [busy, setBusy] = useState<Tool>()
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState<Loaded>()
  const [quality, setQuality] = useState<Meaning & { text: string }>()
  const [directing, setDirecting] = useState(false)
  const [prompt, setPrompt] = useState('')
  const [target, setTarget] = useState('ta-IN')
  const [seconds, setSeconds] = useState<number>()
  const recorder = useRef<MediaRecorder>(null)
  const audioInput = useRef<HTMLInputElement>(null)
  const documentInput = useRef<HTMLInputElement>(null)
  const mounted = useRef(true)
  // Requests take seconds and the script can be edited meanwhile, so results look here.
  const latest = useRef(script)
  latest.current = script

  const recording = seconds !== undefined
  const off = blocked || !!busy || recording
  const usable = !!script.text.trim() && script.text.length <= LIMIT

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      if (recorder.current?.state === 'recording') recorder.current.stop()
    }
  }, [])
  useEffect(() => {
    if (!recording) return
    const started = Date.now()
    const timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - started) / 1000)
      setSeconds(elapsed)
      if (elapsed >= MAX_SECONDS && recorder.current?.state === 'recording') recorder.current.stop()
    }, 250)
    return () => clearInterval(timer)
  }, [recording])

  function load(label: string, text: string, code: string | null, more?: Partial<Loaded>) {
    const before = latest.current
    const language = catalog.languages.find((l) => l.value === code)
    const switched = language && language.value !== before.language_code
    change({
      text,
      language_code: language?.value ?? before.language_code,
      speaker: (switched && language.defaultSpeaker) || before.speaker,
      preset_id: null,
    })
    setLoaded({ label, text, before, ...more })
  }
  async function run(tool: Tool, action: () => Promise<void>) {
    setBusy(tool)
    setError('')
    try {
      if (!live) await new Promise((resolve) => setTimeout(resolve, 400))
      await action()
    } catch (e) {
      setError(reason(e))
    } finally {
      setBusy(undefined)
    }
  }
  const sample = live ? '' : 'Demo sample · '

  const direct = (text: string) =>
    run('direct', async () => {
      const result = live
        ? await api<Direction>('direct-script', { prompt, text, language_code: script.language_code })
        : demoDirection
      load(sample + (text ? 'Enhanced' : 'Written') + ' by Sarvam 105B', result.text, result.language_code)
      setDirecting(false)
    })
  const translate = () =>
    run('translate', async () => {
      const result = live
        ? await api<Translation>('translate', { text: script.text, target_language_code: target })
        : demoTranslation(target)
      load(sample + 'Translated to ' + languageName(target) + ' with Mayura', result.text, target, {
        source: script.text,
      })
    })
  const judge = () =>
    run('gate', async () => {
      const { text, language_code } = script
      const source = current?.source
      const gate = live
        ? api<Evaluation>('prism/evaluate', { text, language_code, source_text: source })
        : Promise.resolve(demoGate)
      const result = live && source ? await compareMeaning(gate, source, text) : { gate: await gate }
      setQuality({ ...result, text })
    })
  const dictate = (audio: Blob) =>
    run('dictate', async () => {
      if (audio.size > MAX_UPLOAD) return setError('The recording is larger than 10 MB.')
      const form = new FormData()
      form.set('file', audio, 'recording')
      const result = live ? await api<Dictation>('dictate', form) : demoDictation
      load(sample + 'Transcribed by Sarvam Dictate', result.text, result.language_code)
    })
  const importDocument = (file: Blob) =>
    run('document', async () => {
      if (file.size > MAX_UPLOAD) return setError('The document is larger than 10 MB.')
      const form = new FormData()
      form.set('file', file, 'document')
      const result = live ? await api<ExtractedDocument>('extract-document', form) : demoDocument
      load(sample + 'Read by Sarvam Document AI', result.parts[0], result.language_code, {
        parts: result.parts,
        part: 0,
      })
    })

  async function record() {
    if (recorder.current?.state === 'recording') return recorder.current.stop()
    if (!live) return dictate(new Blob())
    setError('')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const chunks: Blob[] = []
      const media = new MediaRecorder(stream)
      media.ondataavailable = (e) => chunks.push(e.data)
      media.onstop = () => {
        stream.getTracks().forEach((track) => track.stop())
        if (!mounted.current) return
        setSeconds(undefined)
        void dictate(new Blob(chunks, { type: media.mimeType }))
      }
      if (!mounted.current) return stream.getTracks().forEach((track) => track.stop())
      recorder.current = media
      media.start()
      setSeconds(0)
    } catch {
      setError('The microphone is not available. Allow access, or upload a recording instead.')
    }
  }
  function showPart(part: number) {
    const { parts, before, label } = loaded!
    load(label, parts![part], null, { parts, part, before })
  }

  const icon = (tool: Tool, Icon: typeof Mic) =>
    busy === tool ? <LoaderCircle className="animate-spin" /> : <Icon />
  const over = script.text.length - LIMIT
  // Once the script is edited, going back would throw those edits away.
  const current = loaded?.text === script.text ? loaded : undefined

  return (
    <div className="tools" aria-label="Script tools" role="group">
      <div className="tool-row">
        <button
          className="secondary"
          disabled={off}
          id="direct"
          aria-expanded={directing}
          onClick={() => setDirecting(!directing)}
        >
          {icon('direct', Clapperboard)} AI Script Director
        </button>
        <div className="split">
          <button className="secondary" disabled={off || !usable} id="translate" onClick={translate}>
            {icon('translate', Languages)} Translate Script
          </button>
          <label className="secondary">
            <span>{languageName(target)}</span>
            <ChevronDown />
            <select
              aria-label="Translate to"
              value={target}
              disabled={off}
              onChange={(e) => setTarget(e.target.value)}
            >
              {catalog.languages.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="split">
          <button
            className={'secondary ' + (recording ? 'recording' : '')}
            disabled={blocked || !!busy}
            id="dictate"
            onClick={record}
          >
            {recording ? <Square fill="currentColor" /> : icon('dictate', Mic)}
            {recording ? `Stop · ${seconds} / ${MAX_SECONDS} s` : 'Voice Dictate'}
          </button>
          <button
            className="secondary"
            disabled={off}
            aria-label="Upload a recording"
            title="Upload a recording of up to 30 seconds"
            onClick={() => (live ? audioInput.current!.click() : dictate(new Blob()))}
          >
            <Upload />
          </button>
        </div>
        <button
          className="secondary"
          disabled={off}
          id="import"
          title="PDF, PNG or JPEG, up to 10 pages"
          onClick={() => (live ? documentInput.current!.click() : importDocument(new Blob()))}
        >
          {icon('document', FileText)} Import PDF / Image
        </button>
        <button
          className="secondary"
          disabled={off || !script.text.trim()}
          title="Sarvam Prism scores the wording and the emotion tags. After a translation it also checks the meaning."
          id="quality"
          onClick={judge}
        >
          {icon('gate', ShieldCheck)} Quality Gate
        </button>
        {(
          [
            [audioInput, 'audio/*,.webm,.mp4', dictate],
            [documentInput, '.pdf,.png,.jpg,.jpeg', importDocument],
          ] as const
        ).map(([ref, accept, use]) => (
          <input
            key={accept}
            ref={ref}
            type="file"
            hidden
            accept={accept}
            onChange={(e) => {
              const file = e.target.files?.[0]
              e.target.value = '' // so that the same file can be picked again
              if (file) void use(file)
            }}
          />
        ))}
      </div>
      {directing && (
        <form
          className="director"
          onSubmit={(e) => {
            e.preventDefault()
            if (!off && prompt.trim()) void direct('')
          }}
        >
          <input
            autoFocus
            aria-label="Scene for the script"
            placeholder="Describe a scene, e.g. a grandmother hears her grandson won the match"
            maxLength={LIMIT}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
          <button className="secondary" type="submit" disabled={off || !prompt.trim()}>
            {icon('direct', Sparkles)} Write in {languageName(script.language_code)}
          </button>
          <button
            className="secondary"
            type="button"
            disabled={off || !usable}
            title="Improve the current script. The scene is optional."
            onClick={() => direct(script.text)}
          >
            Enhance current script
          </button>
        </form>
      )}
      <div role="status" className={error || over > 0 ? 'tool-status amber' : 'tool-status'}>
        {error ||
          (busy === 'direct' && 'Sarvam 105B is thinking. This takes up to 20 seconds.') ||
          (current && (
            <>
              <span>{current.label}</span>
              {current.parts && current.parts.length > 1 && (
                <span className="parts">
                  <button
                    className="quiet"
                    aria-label="Previous part"
                    disabled={off || !current.part}
                    onClick={() => showPart(current.part! - 1)}
                  >
                    <ChevronLeft />
                  </button>
                  Part {current.part! + 1} of {current.parts.length}
                  <button
                    className="quiet"
                    aria-label="Next part"
                    disabled={off || current.part === current.parts.length - 1}
                    onClick={() => showPart(current.part! + 1)}
                  >
                    <ChevronRight />
                  </button>
                </span>
              )}
              <button
                className="quiet"
                disabled={off}
                onClick={() => {
                  change(current.before)
                  setLoaded(undefined)
                }}
              >
                <Undo2 /> Undo
              </button>
            </>
          ))}
        {!error && quality?.text === script.text && (
          <>
            {!live && <span>Simulated</span>}
            <QualityPills {...quality} />
          </>
        )}
        {over > 0 && <span>Remove {over} characters to synthesize this script.</span>}
      </div>
    </div>
  )
}
