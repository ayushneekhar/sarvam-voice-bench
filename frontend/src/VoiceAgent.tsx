import { useEffect, useRef, useState } from 'react'
import {
  ArrowUpRight,
  Globe2,
  Headphones,
  LoaderCircle,
  MessagesSquare,
  RotateCcw,
  Send,
  UserRound,
} from 'lucide-react'
import {
  api,
  agentCatalog,
  agentTurn,
  ApiError,
  languageName,
  reason,
  type AgentReply,
  type Choice,
  type TurnRequest,
} from './data'
import { demoPersonas, demoTurn } from './demo'
import { Evidence, Score } from './RoundTrip'
import { Select } from './Studio'
import type { Seed } from './evidence'
import { preflight } from './shield'
import saved from './saved/seed.json'

interface Turn {
  message: string
  reply: AgentReply
  demo: boolean
  seeded?: boolean
}

function seedTurns(seed: Seed): Turn[] {
  return seed.turns.map(t => {
    const script = t.spoken_script ?? t.reply_script ?? ''
    const local = saved.turns.find(s => s.spoken_script === script)
    return {
      message: t.user ?? t.message ?? '',
      reply: { ...t, reply_script: script, audio_url: t.audio_url || local?.audio_url || '' },
      demo: false,
      seeded: true,
    }
  })
}

function historyOf(turns: Turn[], end = turns.length): TurnRequest['history'] {
  // The pipeline accepts at most 20 messages (10 complete exchanges).
  return turns.slice(Math.max(0, end - 10), end).flatMap(({ message, reply }) => [
    { role: 'user' as const, text: message },
    { role: 'assistant' as const, text: reply.reply_script },
  ])
}

export function VoiceAgent({ live, languages }: { live: boolean; languages: Choice[] }) {
  const [available, setAvailable] = useState<Awaited<ReturnType<typeof agentCatalog>>>()
  const [hosted, setHosted] = useState(false)
  const [demo, setDemo] = useState(!live)
  const [offline, setOffline] = useState(false)
  const [shield, setShield] = useState(true)
  const [personaId, setPersonaId] = useState<string>(saved.persona_id)
  const untouched = useRef(true)
  const [language, setLanguage] = useState<string>(saved.language)
  const [draft, setDraft] = useState('')
  const [note, setNote] = useState(saved.note)
  const [turns, setTurns] = useState<Turn[]>(() => seedTurns(saved as Seed))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const results = useRef<HTMLElement>(null)

  useEffect(() => {
    let active = true
    api<Seed>('voice-agent/seeded').then(seed => {
      if (!active || !untouched.current || !seed.turns?.length) return
      setPersonaId(seed.persona_id)
      setLanguage(seed.language)
      setNote(seed.note || '')
      setTurns(seedTurns(seed))
    }).catch(() => { /* The two saved turns are already visible offline. */ })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!live) return
    let active = true
    agentCatalog()
      .then((catalog) => {
        if (active) setAvailable(catalog)
      })
      .catch(() => {
        if (active) {
          setOffline(true)
          setDemo(true)
        }
      })
    return () => {
      active = false
    }
  }, [live])

  if (!demo && !available)
    return (
      <p role="status" className="panel empty">
        Loading personas…
      </p>
    )
  const personas = demo ? demoPersonas : available!.personas
  const persona = personas.find((p) => p.id === personaId) ?? personas[0]
  const selected =
    language || languages.find((l) => l.value === persona.language)?.value || languages[0].value
  function reset() {
    untouched.current = false
    setTurns([])
    setDraft('')
    setError('')
  }

  async function send(text: string) {
    const message = text.trim()
    if (busy || !message) return
    setError('')
    untouched.current = false
    setBusy(true)
    const request: TurnRequest = {
      persona_id: persona.id,
      shield,
      language: selected,
      message,
      history: historyOf(turns),
    }
    let simulated = demo || offline
    try {
      let reply: AgentReply
      try {
        reply = simulated
          ? demoTurn(request)
          : await agentTurn(request, !!available?.pipeline, hosted)
      } catch (e) {
        if (e instanceof ApiError && !['404', '502', '503', '504'].includes(e.message)) throw e
        simulated = true
        setOffline(true)
        reply = demoTurn(request)
      }
      if (simulated) {
        const raw = reply.reply_script
        const result = preflight(raw, selected)
        reply.llm_raw = raw
        if (shield) {
          reply.shield_result = result
          reply.reply_script = result.cleaned
        }
      }
      setTurns([...turns, { message, reply, demo: simulated }])
      setDraft('')
      if (matchMedia('(max-width: 760px)').matches)
        requestAnimationFrame(() =>
          results.current?.scrollIntoView({ block: 'start', behavior: 'smooth' }),
        )
    } catch (e) {
      setDraft(message)
      setError(reason(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="agent-layout">
      <section className="panel agent-compose">
        <div className="flex flex-wrap justify-between items-center gap-2">
          <h2>
            <Headphones />
            Sarvam Voice Agents
          </h2>
          {available && !offline && (
            <button
              disabled={busy}
              className="quiet"
              aria-pressed={demo}
              onClick={() => {
                reset()
                setPersonaId('')
                setLanguage('')
                setDemo(!demo)
              }}
            >
              Demo <span className="toggle" />
            </button>
          )}
        </div>
        <p className="muted" role="status">
          {offline && <span className="amber">Agent API unavailable. </span>}
          {demo || offline
            ? 'New demo turns use scripted replies, simulated scores and a fixed English audio sample.'
            : 'Live turns use credits. Replies are saved to the public bench. Use fictional details.'}
        </p>
        {available?.hosted && !demo && !offline && (
          <button
            className="quiet justify-self-start"
            disabled={busy}
            aria-pressed={hosted}
            onClick={() => {
              reset()
              setHosted(!hosted)
            }}
          >
            Hosted Voice Agent <span className="toggle" />
          </button>
        )}
        <button className="quiet justify-self-start" aria-pressed={shield} disabled={busy} onClick={() => setShield(!shield)}>
          Preflight {shield ? 'ON' : 'OFF'} <span className="toggle"/>
        </button>
        <fieldset disabled={busy} className="agent-fields">
          <Select
            label="Persona"
            icon={<UserRound />}
            choices={personas.map((p) => ({ value: p.id, label: p.name }))}
            value={persona.id}
            onChange={(id) => {
              reset()
              setPersonaId(id)
              setLanguage('')
            }}
          />
          <Select
            label="Language"
            icon={<Globe2 />}
            choices={languages}
            value={selected}
            onChange={(code) => {
              reset()
              setLanguage(code)
            }}
          />
        </fieldset>
        <div>
          <h3 className="mb-1 amber">{persona.role}</h3>
          <p>{persona.system_prompt_summary}</p>
        </div>
        {!!persona.sample_prompts.length && (
          <div className="grid gap-2">
            <h3>Send a stress prompt</h3>
            {persona.sample_prompts.map((prompt) => (
              <button
                className="secondary compact"
                key={prompt}
                disabled={busy}
                onClick={() => send(prompt)}
              >
                {prompt}
                <ArrowUpRight />
              </button>
            ))}
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void send(draft)
          }}
        >
          <textarea
            rows={3}
            maxLength={500}
            aria-label="Message"
            placeholder={turns.length ? 'Ask a follow-up…' : 'Type a message…'}
            value={draft}
            disabled={busy}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                void send(draft)
              }
            }}
          />
          {error && (
            <p role="alert" className="amber">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy || !draft.trim()}>
            {busy ? (
              <>
                <LoaderCircle className="animate-spin" />
                Testing turn…
              </>
            ) : (
              <>
                <Send /> Send turn
              </>
            )}
          </button>
        </form>
        {!!turns.length && (
          <small className="muted">Changing persona, language or mode starts a new chat.</small>
        )}
      </section>
      <section className="panel agent-results" ref={results}>
        <div className="flex justify-between items-center gap-2">
          <h2>
            <MessagesSquare />
            Conversation
          </h2>
          {!!turns.length && (
            <button className="quiet" disabled={busy} onClick={reset}>
              <RotateCcw /> New chat
            </button>
          )}
        </div>
        <div role="status" className="muted">
          {busy
            ? 'Waiting for the reply and Saaras transcript…'
            : turns.length
              ? 'Latest turn first · Reports include up to 10 preceding turns.'
              : 'Send a prompt to hear the reply and compare it with what Saaras heard.'}
        </div>
        {turns[0]?.seeded && note && <p className="muted mt-2">{note}</p>}
        {!turns.length && (
          <ol className="agent-path">
            <li>
              <code>01</code>
              <div>
                {persona.name}
                <p className="muted">Writes a reply in {languageName(selected)}</p>
              </div>
            </li>
            <li>
              <code>02</code>
              <div>
                Bulbul<p className="muted">Turns the tagged script into speech</p>
              </div>
            </li>
            <li>
              <code>03</code>
              <div>
                Saaras<p className="muted">Transcribes the clip for WER and tag checks</p>
              </div>
            </li>
          </ol>
        )}
        {turns
          .map(({ message, reply, demo, seeded }, i) => {
            const fixes = reply.shield_result?.fixes
            const removed = fixes?.filter(f => !f.after).map(f => f.before) ?? reply.shield_removed ?? reply.dropped_tags ?? []
            const normalized = fixes?.filter(f => f.rule === 'normalized_native_numerals') ?? []
            const timings = (['llm', 'tts', 'asr', 'total'] as const).map(
              (k) =>
                (k === 'total' ? 'Total' : k.toUpperCase()) +
                ' ' +
                Math.round(reply.latencies_ms[k]) +
                ' ms',
            )
            return (
              <article key={i} className="agent-turn">
                <div className="flex flex-wrap items-center gap-3 justify-between">
                  <span className="label">
                    Turn {i + 1} · {languageName(selected)}
                    {demo && ' · Demo'}{seeded && ' · Saved conversation'}
                  </span>
                  <Score result={reply} />
                </div>
                <p>
                  <span className="amber">You </span> {message}
                </p>
                <ol className="turn-script">
                  <li><h3>LLM wrote</h3>{reply.llm_raw || reply.shield_result?.original || (removed.length ? 'Raw reply unavailable' : reply.reply_script)}</li>
                  <li><h3>Shield removed</h3><span className="amber">{removed.join(' · ') || 'Nothing removed'}</span></li>
                  {normalized.length > 0 && <li><h3>Normalized</h3>{normalized.map(f => f.before + ' → ' + f.after).join(' · ')}</li>}
                  <li><h3>Bulbul said</h3>{reply.spoken_script ?? reply.reply_script}</li>
                </ol>
                <Evidence
                  turn
                  result={reply}
                  script={reply.reply_script}
                  language={selected}
                  clip={reply.audio_url}
                  request={Object.entries(reply.request_ids ?? {})
                    .filter(([, v]) => v)
                    .map(([k, v]) => k + ' ' + v)
                    .join(', ')}
                  demo={demo}
                  title={'Voice Agent · ' + persona.name + ' · Turn ' + (i + 1)}
                  context={[
                    'Persona: ' + persona.id,
                    ...(reply.engine ? ['Engine: ' + reply.engine] : []),
                    ...historyOf(turns, i).map((m) => m.role + ': ' + m.text),
                    'user: ' + message,
                    'LLM wrote: ' + (reply.llm_raw || reply.shield_result?.original || 'Unavailable'),
                    'Shield removed: ' + (removed.join(', ') || 'None'),
                    timings.join(' · '),
                  ].join('\n')}
                />
                <div className="timings">
                  {timings.map((t) => (
                    <code key={t}>{t}</code>
                  ))}
                </div>
              </article>
            )
          })
          .reverse()}
      </section>
    </div>
  )
}
