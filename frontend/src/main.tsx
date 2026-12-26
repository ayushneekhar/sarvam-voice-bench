import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowUpRight,
  AudioWaveform,
  CircleHelp,
  Cpu,
  FlaskConical,
  Headphones,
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
import { VoiceAgent } from './VoiceAgent'
import { StressMatrix } from './StressMatrix'
import { Cowork } from './Cowork'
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
  { name: 'Voice Agent', icon: Headphones, title: 'Voice Agent Lab' },
]
const products = [
  ['Bulbul', 'synthesize', 'Synthesize speech'],
  ['Saaras', 'stress', 'Run a WER stress test'],
  ['Mayura', 'translate', 'Translate script'],
  ['Sarvam 105B', 'direct', 'AI Script Director'],
  ['Dictate', 'dictate', 'Voice Dictate'],
  ['Document AI', 'import', 'Import PDF or image'],
  ['Prism', 'quality', 'Quality Gate'],
  ['Token Factory', 'opinion', 'Get a second opinion on a saved run'],
  ['Content Studio', 'dub', 'Dub a clip'],
  ['Voice Agents', 'agent', 'Open Voice Agent Lab'],
  ['Cowork', 'cowork', 'Connect a Cowork agent'],
]
const initial: Script = {
  text: example,
  speaker: 'aditya',
  language_code: 'en-IN',
  preset_id: null,
}

function App() {
  const [page, setPage] = useState(0)
  const [agentOpened, setAgentOpened] = useState(false)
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
    if (index === 4) setAgentOpened(true)
    document.querySelectorAll('audio').forEach((player) => player.pause())
    setPage(index)
    window.scrollTo(0, 0)
  }
  function openProduct(target: string) {
    if (target === 'agent') return navigate(4)
    if (target === 'cowork') {
      navigate(3)
    } else if (target === 'opinion') {
      const saved = history.runs[0] ?? leak
      if (!saved) {
        navigate(0)
        notify(
          'Run a WER stress test first, then choose Second opinion to compare Sarvam 105B with a Token Factory model.',
        )
        target = 'stress'
      } else {
        document.querySelectorAll('audio').forEach((player) => player.pause())
        inspect(saved)
      }
    } else {
      navigate(0)
    }
    requestAnimationFrame(() => {
      const control = document.getElementById(target)
      if (!control) return
      const fold = control.closest('details')
      if (fold) fold.open = true
      control.scrollIntoView({ block: 'center' })
      control.focus({ preventScroll: true })
      control.animate(
        [
          { outline: '2px solid var(--gold)', outlineOffset: '3px' },
          { outline: '2px solid transparent', outlineOffset: '3px' },
        ],
        1800,
      )
    })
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
                Test speech across 11 Indian languages with {products.length} Sarvam products.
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
            <button className="secondary compact" onClick={() => navigate(3)}>
              Stress Probe Matrix <ArrowUpRight />
            </button>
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
        {agentOpened && mode !== 'Connecting' && (
          <div hidden={page !== 4}>
            <VoiceAgent key={mode} live={live} languages={options.languages} />
          </div>
        )}
        {page === 4 && mode === 'Connecting' && <p role="status">Connecting…</p>}
        {page === 3 && (
          <>
            <StressMatrix />
            <Cowork />
            <section className="panel findings">
              <h2>Unsupported tags can become speech</h2>
              <p>
                Bulbul read angle brackets aloud. Saaras heard “less than calm, greater than” and
                “less than surprised, greater than”. The probe recorded 87.5% WER and zero API
                warnings.
              </p>
              {hear}
              <h2>Order codes can change letters</h2>
              <p>
                In 4 of 5 clips, IND-2026-049 was spelled “I D N” or “I D A”. The digits were right
                and the API gave no warning. Listen under “OTPs, UPI IDs and codes” above.
              </p>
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
                Dictate edits speech into finished text. Compare it with the Saaras transcript on
                the same recording to see what the cleanup changes.
              </p>
            </section>
          </>
        )}
        <footer aria-label="Sarvam products">
          <Cpu />
          {products.map(([product, target, action]) => (
            <button key={product} title={action} onClick={() => openProduct(target)}>
              {product}
            </button>
          ))}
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
              with Token Factory embeddings. Second opinion asks Sarvam 105B and an open-weight
              model on Token Factory for the main cause, and shows whether they agree.
            </p>
            <h3>Cowork Connector</h3>
            <p>
              The connector on the Findings page lets a Sarvam Cowork agent read the audit and the
              findings report. The agent can run it every day. It uses saved evidence and no
              credits.
            </p>
          </div>
        </Dialog>
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
