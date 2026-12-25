import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowUpRight,
  AudioWaveform,
  CircleHelp,
  Cpu,
  FlaskConical,
  Layers,
  RefreshCw,
  X,
} from 'lucide-react'
import {
  api,
  ApiError,
  catalog,
  example,
  fallback,
  sampleClip,
  summarize,
  type Benchmarks,
  type BenchmarkRun,
  type Clip,
  type Health,
  type Script,
  type Synthesis,
} from './data'
import { demoRuns, simulate } from './demo'
import { Studio, type Action, type Execute } from './Studio'
import { Bench, Dialog, RunDetail } from './Bench'
import { Showcase } from './Showcase'
import type { DubJob } from './Dub'
import '@fontsource-variable/geist'
import '@fontsource-variable/jetbrains-mono'
import './style.css'

const tabs = [
  { name: 'Studio', icon: AudioWaveform, title: 'Catch what your voice model says by mistake.' },
  { name: 'Stress Bench', icon: FlaskConical, title: 'WER & Tag-Leak Stress Bench' },
  { name: 'Showcase', icon: Layers, title: 'Multilingual Showcase' },
  { name: 'Findings', icon: CircleHelp, title: 'Beta tester findings' },
]
const initial: Script = {
  text: example,
  speaker: 'aditya',
  language_code: 'en-IN',
  preset_id: null,
}

function App() {
  const [page, setPage] = useState(0)
  const [help, setHelp] = useState(false)
  const [mode, setMode] = useState<'Connecting' | 'Demo mode' | 'API online'>('Connecting')
  const [options, setOptions] = useState(fallback)
  const [script, change] = useState(initial)
  const [clip, setClip] = useState<Clip & { input?: Script }>()
  const [dub, setDub] = useState<DubJob>()
  const [featured, setFeatured] = useState(false)
  const [before, setBefore] = useState<BenchmarkRun>()
  const [history, setHistory] = useState<Benchmarks>(() => summarize(demoRuns()))
  const [run, inspect] = useState<BenchmarkRun>()
  const [pending, setPending] = useState<{ action: Action; text: string }>()
  const [notice, notify] = useState('')
  const live = mode === 'API online'
  async function connect() {
    setMode('Connecting')
    notify('')
    try {
      const [health, data] = await Promise.all([api<Health>('health'), catalog()])
      if (!health.ok || !health.api_key_configured || !health.model_configured) throw Error()
      setOptions(data)
      change((prev) => ({
        ...prev,
        preset_id: null,
        language_code:
          data.languages.find((l) => l.value === prev.language_code)?.value ||
          data.languages[0].value,
        speaker:
          data.languages.find((l) => l.value === prev.language_code)?.defaultSpeaker ||
          data.voices[0].value,
      }))
      setClip(undefined)
      setMode('API online')
      setHistory(summarize([]))
    } catch {
      setClip(sampleClip)
      setMode('Demo mode')
    }
  }
  useEffect(() => {
    void connect()
  }, [])
  useEffect(() => {
    if (!live || pending || (page !== 1 && history.runs.length)) return
    let active = true
    api<Benchmarks>('benchmarks')
      .then((data) => {
        if (active) setHistory(data)
      })
      .catch(() => {
        if (active) notify('Could not refresh benchmark history. Reopen the bench to retry.')
      })
    return () => {
      active = false
    }
  }, [page, live, pending])
  useEffect(() => {
    if (clip && clip.id !== 'sample' && matchMedia('(max-width: 760px)').matches)
      document
        .getElementById('studio-output')
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [clip])
  const leak =
    history.featured_leak_run ??
    history.runs
      .filter((r) => r.tag_leak_detected)
      .sort((a, b) => b.leaked_tags.length - a.leaked_tags.length || b.wer - a.wer)[0]
  const hear = (
    <button
      className="primary compact"
      disabled={!live || !leak || !!pending}
      onClick={() => {
        document.querySelector<HTMLAudioElement>('#studio-output audio')?.pause()
        setFeatured(true)
        inspect(leak)
      }}
    >
      Hear a real tag leak →
    </button>
  )
  function remember(result: BenchmarkRun) {
    setHistory((prev) => ({
      ...summarize([result, ...prev.runs.filter((r) => r.id !== result.id)]),
      featured_leak_run: prev.featured_leak_run,
    }))
  }
  function navigate(index: number) {
    notify('')
    setPage(index)
    window.scrollTo(0, 0)
  }
  const execute: Execute = async (action, input) => {
    const { text, language_code, speaker, preset_id } = input
    const body = { text, language_code, speaker }
    setPending({ action, text })
    notify('')
    try {
      if (!live) await new Promise((resolve) => setTimeout(resolve, 400))
      if (action === 'stress-test') {
        const result = live
          ? await api<BenchmarkRun>(action, { ...body, preset_id })
          : simulate(input)
        remember(result)
        navigate(1)
        inspect(result)
      } else if (live) {
        const result = await api<Synthesis>(action, body)
        if (!result.audio_base64 || !result.mime_type.startsWith('audio/')) throw Error()
        setClip({
          ...result,
          input,
          src: 'data:' + result.mime_type + ';base64,' + result.audio_base64,
        })
        setPage(0)
      } else {
        setClip({ ...sampleClip, id: String(Date.now()) })
        notify(
          'Demo mode uses a fixed sample recording. Connect the API to hear your script and voice.',
        )
      }
    } catch (error) {
      const status =
        error instanceof Error && /^\d{3}$/.test(error.message)
          ? ' (HTTP ' + error.message + ')'
          : ''
      const message = error instanceof Error ? error.message : ''
      const limited = message === '429' && error instanceof ApiError && error.detail
      const fields: Record<string, string> = {
        text: 'script',
        language_code: 'language',
        speaker: 'voice',
        preset_id: 'preset',
      }
      notify(
        limited ||
          (Object.hasOwn(fields, message)
            ? 'Check the selected ' + fields[message] + ' and try again.'
            : 'The request failed' +
              status +
              '. Check the script and API connection, then try again.'),
      )
    } finally {
      setPending(undefined)
    }
  }
  return (
    <>
      <header>
        <div className="shell topbar">
          <button className="brand" onClick={() => navigate(0)}>
            <img src="/mark.svg" alt="" />
            Sarvam Voice Lab
          </button>
          <nav aria-label="Workspace">
            {tabs.map(({ name, icon: Icon }, i) => (
              <button
                key={name}
                aria-current={page === i ? 'page' : undefined}
                onClick={() => navigate(i)}
              >
                <Icon />
                {name}
              </button>
            ))}
          </nav>
          <div className="flex items-center gap-5">
            <button className={'status ' + (live ? 'online' : '')} onClick={() => setHelp(true)}>
              <i />
              {mode}
            </button>
            <button className="quiet help" aria-label="Help" onClick={() => setHelp(true)}>
              <CircleHelp />
            </button>
          </div>
        </div>
      </header>
      <main className="shell">
        <div className="page-title">
          <div>
            <h1>{tabs[page].title}</h1>
            {page === 0 && (
              <p className="muted mt-2">
                Test speech across 11 Indian languages with 9 Sarvam products.
              </p>
            )}
          </div>
          {page === 0 && (
            <div className="flex flex-wrap gap-2 items-center">
              {hear}
              <button className="secondary browse" onClick={() => navigate(2)}>
                <Layers />
                Browse presets
                <ArrowUpRight />
              </button>
            </div>
          )}
          {page === 1 && (
            <span className="muted">{live ? 'Sarvam Saaras ASR' : 'Simulated results'}</span>
          )}
          {page === 2 && <span className="muted">{options.presets.length} presets</span>}
        </div>
        {notice && (
          <div role="status" className="notice">
            {notice}
            <button aria-label="Dismiss" onClick={() => notify('')}>
              <X />
            </button>
          </div>
        )}
        {page === 0 && (
          <Studio
            catalog={options}
            script={script}
            change={change}
            execute={execute}
            clip={clip}
            live={live}
            dub={dub}
            setDub={setDub}
            pending={mode === 'Connecting' ? 'connecting' : pending?.action}
          />
        )}
        {page === 1 && <Bench data={history} inspect={inspect} />}
        {page === 2 && (
          <Showcase
            presets={options.presets}
            execute={execute}
            pending={mode === 'Connecting' ? 'connecting' : pending?.text}
            load={(p) => {
              change(p)
              navigate(0)
            }}
          />
        )}
        {page === 3 && (
          <section className="panel findings">
            <h2>Unsupported tags can become speech</h2>
            <p>
              Bulbul read angle brackets aloud. Saaras heard “less than calm, greater than” and
              “less than surprised, greater than”. The probe recorded 87.5% WER and zero API
              warnings.
            </p>
            {hear}
            <h2>Six exact matches in 11 languages</h2>
            <p>
              The baseline averaged 3.3% word error rate with no detected tag leaks. Each language
              had one short script.
            </p>
            <h2>Hinglish can change scripts</h2>
            <p>
              The same word in Latin and Devanagari counts as a mismatch. Listen before treating
              every edit as a pronunciation error.
            </p>
            <h2>Dictate and Saaras answer different questions</h2>
            <p>
              Dictate edits speech into finished text. Compare it with the Saaras transcript on the
              same recording to see what the cleanup changes.
            </p>
          </section>
        )}
        <footer>
          <Cpu /> Built on Bulbul <span>·</span> Saaras <span>·</span> Mayura <span>·</span> Sarvam
          105B <span>·</span> Dictate <span>·</span> Document AI{' '}
          <span>·</span> Prism <span>·</span> Token Factory <span>·</span> Content Studio
        </footer>
      </main>
      {run && (
        <RunDetail
          key={run.id}
          run={run}
          demo={!live}
          featured={featured}
          before={before}
          retested={(next) => {
            setBefore(run)
            setFeatured(false)
            remember(next)
            change({
              text: next.raw_text,
              language_code: next.language_code,
              speaker: next.speaker,
              preset_id: null,
            })
            inspect(next)
          }}
          close={() => {
            inspect(undefined)
            setFeatured(false)
            setBefore(undefined)
          }}
          load={(text) => {
            const { language_code, speaker } = run
            change({ text, language_code, speaker, preset_id: null })
            inspect(undefined)
            setFeatured(false)
            setBefore(undefined)
            navigate(0)
          }}
        />
      )}
      {help && (
        <Dialog title="Sarvam Voice Lab" close={() => setHelp(false)}>
          <div className="guide">
            <h3>{mode}</h3>
            {!live ? (
              <>
                <p>
                  The API is offline or unconfigured. Demo mode uses a fixed English sample from
                  Sound and simulated results for this session. Connecting replaces demo history
                  with live results.
                </p>
                <button
                  className="secondary"
                  disabled={!!pending || mode === 'Connecting'}
                  onClick={() => {
                    setHelp(false)
                    void connect()
                  }}
                >
                  <RefreshCw />
                  Retry connection
                </button>
              </>
            ) : (
              <p>
                Studio is connected. Replay the saved leak for free or synthesize your own script.
              </p>
            )}
            <h3>Expressive Studio</h3>
            <p>
              Place the cursor in your script, then choose an emotion or sound. Live preview
              highlights the tags as you type. Press Ctrl or ⌘ with Enter to synthesize.
            </p>
            <h3>Script tools</h3>
            <p>
              AI Script Director writes or improves a tagged script with Sarvam 105B. Translate
              Script uses Mayura and keeps every tag in place. Voice Dictate turns speech into clean
              text with Sarvam Dictate, and Import reads a PDF or image with Sarvam Document AI.
              Recordings and documents are sent to Sarvam and are not stored by this app.
            </p>
            <p>
              Quality Gate asks Sarvam Prism how likely it is that the script sounds natural and that
              each emotion tag fits its words. Right after a translation it also checks that the
              meaning survived.
            </p>
            <h3>Dub clip</h3>
            <p>
              Sarvam Content Studio repeats a clip of up to 30 seconds in another language with the
              same voice. The upload goes to Sarvam and is not stored by this app. The dubbed clip is
              kept for about a day under a private link.
            </p>
            <h3>Stress Bench</h3>
            <p>
              A test sends speech back through Sarvam Saaras ASR. Word and character error rates
              (WER and CER) measure edits against the expected spoken text. Lower is better. A tag
              leak means the transcript includes a spoken cue.
            </p>
            <p>
              Open a run to ask Sarvam 105B what went wrong, to compare Saaras with Dictate, and to
              see <span className="removed">missing words</span> and{' '}
              <span className="added">added words</span>. Highlighting ignores case and punctuation.
              Check meaning asks Sarvam Prism whether the message survived, and compares both texts
              with Token Factory embeddings.
            </p>
          </div>
        </Dialog>
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
