import { useMemo, useEffect, useRef, useState, type ReactNode } from 'react'
import {
  AudioLines,
  ChevronDown,
  Eye,
  FlaskConical,
  Globe2,
  LoaderCircle,
  Mic2,
  NotebookPen,
  SlidersHorizontal,
  Smile,
  Trash2,
  Waves,
} from 'lucide-react'
import { preflight } from './shield'
import { Preflight } from './Preflight'
import { CopyButton, Player } from './Player'
import { DubPanel, type DubJob } from './Dub'
import { ScriptTools } from './Tools'
import type { Catalog, Choice, Clip, Script } from './data'

export function Highlight({ text }: { text: string }) {
  return text.split(/(<[^<>\n]+>|\[[^\]\n]+\])/g).map((part, i) =>
    i % 2 ? (
      <span className={part.startsWith('<') ? 'amber' : 'cue'} key={i}>
        {part}
      </span>
    ) : (
      part
    ),
  )
}

function TagRow({
  sound,
  tags,
  insert,
}: {
  sound?: boolean
  tags: string[]
  insert: (tag: string) => void
}) {
  const [all, setAll] = useState(false)
  return (
    <div className={'tag-row ' + (sound ? 'sound' : 'emotion')}>
      <span>
        {sound ? <Waves /> : <Smile />}
        {sound ? 'Sounds' : 'Emotions'}
      </span>
      <div className="flex flex-wrap gap-2">
        {tags.slice(0, all ? undefined : 6).map((tag) => (
          <button key={tag} onMouseDown={(e) => e.preventDefault()} onClick={() => insert(tag)}>
            {tag}
          </button>
        ))}
        {tags.length > 6 && (
          <button className="more" onClick={() => setAll(!all)} aria-expanded={all}>
            {all ? 'Less' : '+' + (tags.length - 6)}
          </button>
        )}
      </div>
    </div>
  )
}

export function Select({
  label,
  icon,
  choices,
  value,
  onChange,
}: {
  label: string
  icon?: ReactNode
  choices: Choice[]
  value: string
  onChange: (value: string) => void
}) {
  return (
    <label className="field">
      {label}
      <span>
        {icon}
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          {choices.map((choice) => (
            <option key={choice.value} value={choice.value}>
              {choice.label}
            </option>
          ))}
        </select>
        <ChevronDown />
      </span>
    </label>
  )
}

export type Action = 'synthesize' | 'stress-test'
export type Execute = (action: Action, script: Script) => void

function MobileFold({ label, children }: { label: string; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    const wide = matchMedia('(min-width: 640px)')
    const sync = () => {
      ref.current!.open = wide.matches
    }
    sync()
    wide.addEventListener('change', sync)
    return () => wide.removeEventListener('change', sync)
  }, [])
  return (
    <details ref={ref} className="mobile-fold">
      <summary>{label}</summary>
      {children}
    </details>
  )
}

export function Studio({
  shield, toggleShield,
  catalog,
  script,
  change,
  execute,
  clip,
  live,
  pending,
  dub,
  setDub,
}: {
  shield: boolean
  toggleShield: () => void
  catalog: Catalog
  script: Script
  change: (script: Script) => void
  execute: Execute
  clip?: Clip & { input?: Script }
  live: boolean
  pending?: Action | 'connecting'
  dub?: DubJob
  setDub: (job?: DubJob) => void
}) {
  const { text, language_code, speaker } = script
  const input = useRef<HTMLTextAreaElement>(null)
  const mirror = useRef<HTMLDivElement>(null)
  const [preview, setPreview] = useState(true)
  const cues = Array.from(text.matchAll(/<[^<>\n]+>|\[[^\]\n]+\]/g))
  const [limit, setLimit] = useState(false)
  const result = useMemo(() => preflight(text, language_code), [text,language_code])
  const disabled = (shield && !result.cleaned) || !!pending || !text.trim() || text.length > 500
  function edit(changes: Partial<Script>) {
    setLimit(false)
    change({ ...script, ...changes, preset_id: null })
  }
  function insert(tag: string) {
    const el = input.current!
    const start = el.selectionStart,
      end = el.selectionEnd
    const left = text.slice(0, start),
      right = text.slice(end)
    const added = (/\S$/.test(left) ? ' ' : '') + tag + (/^\s/.test(right) ? '' : ' ')
    if ((left + added + right).length > 500) {
      setLimit(true)
      return
    }
    edit({ text: left + added + right })
    el.focus()
    requestAnimationFrame(() => {
      el.setSelectionRange(start + added.length, start + added.length)
      if (!right) el.scrollTop = el.scrollHeight
    })
  }
  return (
    <>
      <div className="studio-grid">
        <section className="panel composer">
          <div className="flex items-center justify-between">
            <h2>
              <NotebookPen /> Script composer
            </h2>
            <div className="flex items-center gap-3">
              <CopyButton label="Copy script" value={text} />
              <button
                className="quiet"
                title="Clear script"
                aria-label="Clear script"
                onClick={() => {
                  edit({ text: '' })
                  input.current?.focus()
                }}
              >
                <Trash2 />
              </button>
            </div>
          </div>
          <MobileFold label="Sarvam AI Tools">
            <ScriptTools
              catalog={catalog}
              script={script}
              change={change}
              live={live}
              blocked={!!pending}
            />
          </MobileFold>
          <div className="editor">
            <div className="script">
              <div ref={mirror} aria-hidden="true">
                {preview && <Highlight text={text + '\n'} />}
              </div>
              <textarea
                ref={input}
                className={preview ? 'highlighted' : ''}
                aria-label="Script"
                spellCheck={false}
                value={text}
                maxLength={500}
                placeholder="Write your script here…"
                onChange={(e) => edit({ text: e.target.value })}
                onScroll={(e) => {
                  mirror.current!.scrollTop = e.currentTarget.scrollTop
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                    e.preventDefault()
                    if (!disabled) execute('synthesize', script)
                  }
                }}
              />
            </div>
            <div className="preview-strip">
              <button aria-pressed={preview} onClick={() => setPreview(!preview)}>
                <Eye />
                Live preview
                <span className="toggle" />
              </button>
              <div className="cue-list">
                {preview &&
                  cues.map(({ 0: tag, index }) => (
                    <button
                      key={index}
                      className={tag.startsWith('<') ? 'amber' : 'cue'}
                      title={'Select ' + tag}
                      aria-label={'Select ' + tag + ' at position ' + (index + 1)}
                      onClick={() => {
                        input.current!.focus()
                        input.current!.setSelectionRange(index, index + tag.length)
                      }}
                    >
                      {tag}
                    </button>
                  ))}
              </div>
              <code className={limit || text.length >= 480 ? 'amber' : ''}>
                {limit && 'Tag too long · '}
                {text.length} / 500
              </code>
            </div>
          </div>
          <Preflight raw={text} result={result} enabled={shield} toggle={toggleShield} apply={text => edit({text})}/>
          <MobileFold label="Emotions & sounds">
            <div className="tag-tray">
              <TagRow tags={catalog.emotion_tags} insert={insert} />
              <TagRow tags={catalog.sound_tags} insert={insert} sound />
            </div>
          </MobileFold>
        </section>
        <section className="panel settings">
          <h2>
            <SlidersHorizontal /> Voice settings
          </h2>
          <Select
            label="Language"
            icon={<Globe2 />}
            choices={catalog.languages}
            value={language_code}
            onChange={(value) => {
              const selected = catalog.languages.find((l) => l.value === value)
              edit({ language_code: value, speaker: selected?.defaultSpeaker || speaker })
            }}
          />
          <Select
            label="Voice"
            icon={<Mic2 />}
            choices={catalog.voices}
            value={speaker}
            onChange={(value) => edit({ speaker: value })}
          />
          <div className="actions">
            <button
              className="primary"
              id="synthesize"
              disabled={disabled}
              onClick={() => execute('synthesize', script)}
            >
              {pending === 'connecting' ? (
                'Connecting…'
              ) : pending === 'synthesize' ? (
                <>
                  <LoaderCircle className="animate-spin" />
                  Synthesizing…
                </>
              ) : (
                <>
                  <AudioLines />
                  Synthesize<kbd>{/Mac/.test(navigator.platform) ? '⌘' : 'Ctrl'} ↵</kbd>
                </>
              )}
            </button>
            <button
              className="secondary"
              id="stress"
              disabled={disabled}
              onClick={() => execute('stress-test', script)}
            >
              {pending === 'stress-test' ? (
                <>
                  <LoaderCircle className="animate-spin" />
                  Testing…
                </>
              ) : (
                <>
                  <FlaskConical />
                  Run WER Stress Test
                </>
              )}
            </button>
            {live && (
              <small className="muted">
                Stress-test runs are saved to the public bench history.
              </small>
            )}
          </div>
        </section>
      </div>
      <div id="studio-output">
        {clip?.input &&
          (clip.input.text !== text ||
            clip.input.language_code !== language_code ||
            clip.input.speaker !== speaker) && (
            <p role="status" className="amber mb-3">
              Script changed — re-synthesize to update
            </p>
          )}
        {clip ? (
          <Player key={clip.id} clip={clip} />
        ) : (
          <p className="panel p-5 muted">Synthesize a script to inspect the recording and audio quality.</p>
        )}
      </div>
      <DubPanel catalog={catalog} clip={clip} live={live} job={dub} setJob={setDub} />
    </>
  )
}
