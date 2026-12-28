import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  AudioWaveform,
  CircleHelp,
  Cpu,
  Ear,
  FileText,
  FlaskConical,
  Github,
  Headphones,
  Play,
  Plug,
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
  supported,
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
import { VoiceAgent } from './VoiceAgent'
import { Findings } from './Findings'
import { EarTest } from './EarTest'
import { Products } from './Products'
import { preflight } from './shield'
import { Showcase } from './Showcase'
import { ErrorBoundary } from './ErrorBoundary'
import type { DubJob } from './Dub'
import '@fontsource-variable/geist'
import '@fontsource-variable/jetbrains-mono'
import './style.css'
import './verdict.css'

const tabs = [
  { path: '#/', name: 'Findings', icon: FlaskConical, title: 'Findings' },
  { path: '#/studio', name: 'Studio', icon: AudioWaveform, title: 'Expressive Studio' },
  { path: '#/voice-agent', name: 'Voice Agent', icon: Headphones, title: 'Voice Agent Lab' },
  { path: '#/products', name: 'Products', icon: Cpu, title: '11 Sarvam products' },
  { path: '#/ear-test', name: 'Ear Test', icon: Ear, title: 'Can Your Ear Beat WER?' },
]

const repo = 'https://github.com/ayushneekhar/sarvam-voice-bench'

function route() {
  const bug = location.hash.match(/^#\/bug\/(\d+)$/)
  return { page: Math.max(0, tabs.findIndex(t => t.path === location.hash)), id: bug ? Number(bug[1]) : undefined }
}

const initial: Script = {
  text: example,
  speaker: 'aditya',
  language_code: 'en-IN',
  preset_id: null,
}

function App() {
  const [{page, id}, setRoute] = useState(route)
  const [agentOpened, setAgentOpened] = useState(page === 2)
  const [shield, setShield] = useState(true)
  const [target, focusProduct] = useState('')
  const [help, setHelp] = useState(false)
  const [mode, setMode] = useState<'Connecting' | 'Demo mode' | 'API online'>('Connecting')
  const [options, setOptions] = useState(fallback)
  const [script, change] = useState(initial)
  const [clip, setClip] = useState<Clip & { input?: Script }>()
  const [dub, setDub] = useState<DubJob>()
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
    if (!location.hash) window.history.replaceState(null, '', '#/')
    void connect()
    function follow() {
      const next = route()
      notify('')
      inspect(undefined)
      setBefore(undefined)
      if (next.page === 2) setAgentOpened(true)
      document.querySelectorAll('audio').forEach(a => a.pause())
      setRoute(next)
      window.scrollTo(0,0)
    }
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])
  useEffect(() => {
    if (!live || pending || (page !== 0 && history.runs.length)) return
    let active = true
    api<Benchmarks>('benchmarks')
      .then((data) => {
        if (active) setHistory(data)
      })
      .catch(() => {
        if (active) notify('Could not refresh benchmark history. Return to Findings to retry.')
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
  function remember(result: BenchmarkRun) {
    setHistory((prev) => ({
      ...summarize([result, ...prev.runs.filter((r) => r.id !== result.id)]),
      featured_leak_run: prev.featured_leak_run,
    }))
  }
  function navigate(index: number) {
    location.hash = tabs[index].path
  }
  function openProduct(target: string) {
    if (target === 'agent') return navigate(2)
    if (target === 'opinion') {
      const saved = history.featured_leak_run ?? history.runs[0]
      if (saved) return inspect(saved)
      target = 'stress'
    }
    if (target !== 'cowork') navigate(1)
    focusProduct(target)
  }
  useEffect(() => {
    if (!target) return
    const control = document.getElementById(target)
    if (!control) return
    const fold = control.closest('details')
    if (fold) fold.open = true
    control.scrollIntoView({ block: 'center' })
    control.focus({ preventScroll: true })
    control.animate([{outline:'2px solid var(--gold)'},{outline:'2px solid transparent'}],1800)
    focusProduct('')
  }, [target,page])

  const execute: Execute = async (action, input) => {
    const { text, language_code, speaker, preset_id } = input
    const body = { text, language_code, speaker, shield }
    setPending({ action, text })
    notify('')
    try {
      if (shield && (!live || !await supported('shield/examples'))) body.text = preflight(text, language_code).cleaned
      if (!live) await new Promise((resolve) => setTimeout(resolve, 400))
      if (action === 'stress-test') {
        const result = live
          ? await api<BenchmarkRun>(action, { ...body, preset_id })
          : simulate({...input, text: body.text})
        remember(result)
        inspect(result)
      } else if (live) {
        const result = await api<Synthesis>(action, body)
        if (!result.audio_base64 || !result.mime_type.startsWith('audio/')) throw Error()
        setClip({
          ...result,
          input,
          src: 'data:' + result.mime_type + ';base64,' + result.audio_base64,
        })
        navigate(1)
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
            <img src="/favicon.svg" alt="" />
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
            <a className="quiet top-link" href="/demo-v3.mp4" target="_blank" rel="noreferrer" aria-label="Watch the 60s film" title="Watch the 60s film"><Play /></a>
            <a className="quiet top-link" href={repo} target="_blank" rel="noreferrer" aria-label="GitHub" title="GitHub"><Github /></a>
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
        {page !== 0 && page !== 4 && <div className="page-title">
          <h1>{tabs[page].title}</h1>
          {page === 1 && <button className="secondary compact" onClick={() => {
            const fold = document.querySelector<HTMLDetailsElement>('#presets')!
            fold.open = true
            fold.scrollIntoView({block: 'start'})
          }}>Browse presets</button>}
        </div>}
        {notice && (
          <div role="status" className="notice">
            {notice}
            <button aria-label="Dismiss" onClick={() => notify('')}>
              <X />
            </button>
          </div>
        )}
        <ErrorBoundary>
        {page === 0 && <Findings id={id}><Bench data={history} inspect={inspect} /></Findings>}
        {page === 1 && <>
          <Studio
            shield={shield}
            toggleShield={() => setShield(!shield)}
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
          <details className="fold" id="presets">
          <summary>Showcase · {options.presets.length} presets</summary>
          <Showcase
            presets={options.presets}
            execute={execute}
            pending={mode === 'Connecting' ? 'connecting' : pending?.text}
            load={(p) => {
              change(p)
              window.scrollTo(0,0)
            }}
          />
          </details>
        </>}
        {agentOpened && mode !== 'Connecting' && (
          <div hidden={page !== 2}>
            <VoiceAgent key={mode} live={live} languages={options.languages} />
          </div>
        )}
        {page === 2 && mode === 'Connecting' && <p role="status">Connecting…</p>}
        {page === 3 && <Products open={openProduct}/>}
        {page === 4 && <EarTest/>}
        </ErrorBoundary>
      </main>
      <footer className="shell site-footer">
        <span>Sarvam Voice Lab · Beta Testers Track</span>
        <nav aria-label="More">
          <a className="quiet" href="/demo-v3.mp4" target="_blank" rel="noreferrer"><Play /> Watch 60s Film</a>
          <a className="quiet" href={repo + '/blob/main/docs/TTS_ENGINEERING_REPORT.md'} target="_blank" rel="noreferrer"><FileText /> 1-Page TTS Report</a>
          <a className="quiet" href={repo} target="_blank" rel="noreferrer"><Github /> GitHub</a>
          <button className="quiet" onClick={() => {
            navigate(3)
            focusProduct('cowork')
          }}><Plug /> Cowork MCP</button>
        </nav>
      </footer>
      {run && (
        <RunDetail
          key={run.id}
          run={run}
          demo={!live}
          shield={shield}
          before={before}
          retested={(next) => {
            setBefore(run)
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
            setBefore(undefined)
          }}
          load={(text) => {
            const { language_code, speaker } = run
            change({ text, language_code, speaker, preset_id: null })
            inspect(undefined)
            setBefore(undefined)
            navigate(1)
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
                  Findings, Shield comparisons and the opening conversation replay saved recordings.
                  New demo requests use a fixed English sample and simulated results.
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
              highlights the tags as you type. Preflight removes unsupported markup before speech.
              Turn it off to test the original. Press Ctrl or ⌘ with Enter to synthesize.
            </p>
            <h3>Script tools</h3>
            <p>
              AI Script Director writes or improves a tagged script with Sarvam 105B. Translate
              Script uses Mayura and keeps every tag in place. Voice Dictate turns speech into clean
              text with Sarvam Dictate, and Import reads a PDF or image with Sarvam Document AI.
              Recordings and documents are sent to Sarvam and are not stored by this app.
            </p>
            <p>
              Quality Gate asks Sarvam Prism how likely it is that the script sounds natural and
              that each emotion tag fits its words. Right after a translation it also checks that
              the meaning survived.
            </p>
            <h3>Dub clip</h3>
            <p>
              Sarvam Content Studio repeats a clip of up to 30 seconds in another language with the
              same voice. The upload goes to Sarvam and is not stored by this app. The dubbed clip
              is kept for about a day under a private link.
            </p>
            <h3>Voice Agent Lab</h3>
            <p>
              Send a prompt or type a follow-up. Live turns send the conversation to the API and use
              credits. Demo replies use a fixed recording. Copied turn reports include the preceding
              messages.
            </p>
            <h3>All Probes · Findings</h3>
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
              with Token Factory embeddings. Second opinion asks Sarvam 105B and an open-weight
              model on Token Factory for the main cause, and shows whether they agree.
            </p>
            <h3>Cowork Connector</h3>
            <p>
              The connector on the Products page lets a Sarvam Cowork agent read the audit and the
              findings report. The agent can run it every day. It uses saved evidence and no
              credits.
            </p>
          </div>
        </Dialog>
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<ErrorBoundary><App /></ErrorBoundary>)
