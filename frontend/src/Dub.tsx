import { useEffect, useRef, useState } from 'react'
import { Clapperboard, Download, Globe2, LoaderCircle, Upload, Users } from 'lucide-react'
import { api, languageName, reason, type Catalog, type Clip, type Dub, type Script } from './data'
import { Select } from './Studio'

const MAX_UPLOAD = 10 * 1024 * 1024
const MAX_FAILURES = 5

/** Kept by the app, so that a running job survives a visit to another tab. */
export interface DubJob extends Dub {
  original: string
  source: string
  target: string
}

export function DubPanel({
  catalog,
  clip,
  live,
  job,
  setJob,
}: {
  catalog: Catalog
  clip?: Clip & { input?: Script }
  live: boolean
  job?: DubJob
  setJob: (job?: DubJob) => void
}) {
  const [file, setFile] = useState<File>()
  const [source, setSource] = useState('auto')
  const [picked, setTarget] = useState('hi-IN')
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const players = useRef<HTMLDivElement>(null)
  // Only a clip from this session is saved on the server under an ID that can be dubbed.
  const spoken = clip?.input && !clip.demo ? clip : undefined
  const from = file ? source : (spoken?.input?.language_code ?? 'auto')
  const targets = catalog.languages.filter((l) => l.value !== from)
  const target = picked === from ? targets[0].value : picked
  const running = job?.status === 'running'

  useEffect(() => {
    if (!job || job.status !== 'running') return
    let failures = 0
    let timer = setTimeout(poll, 4000)
    let active = true
    async function poll() {
      try {
        const next = await api<Dub>('dub/' + job!.id)
        failures = 0
        if (!active) return
        setJob({ ...job!, ...next })
        if (next.status !== 'running') return
      } catch (e) {
        if (!active) return
        // One lost request is no reason to give up on a job that is paid for.
        if (++failures >= MAX_FAILURES) {
          setJob({ ...job!, status: 'failed', step: reason(e) })
          return
        }
      }
      timer = setTimeout(poll, 4000)
    }
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [job?.id, job?.status])

  async function start() {
    setError('')
    if (file && file.size > MAX_UPLOAD) return setError('The clip is larger than 10 MB.')
    const form = new FormData()
    if (file) form.set('file', file)
    else form.set('clip_id', spoken!.id)
    form.set('source_language_code', from)
    form.set('target_language_code', target)
    setStarting(true)
    try {
      const started = await api<Dub>('dub', form)
      if (job?.original.startsWith('blob:')) URL.revokeObjectURL(job.original)
      const original = file ? URL.createObjectURL(file) : spoken!.src
      setJob({ ...started, original, source: from, target })
    } catch (e) {
      setError(reason(e))
    } finally {
      setStarting(false)
    }
  }

  const sides = job && [
    { name: 'Original', language: job.source, src: job.original },
    { name: 'Dubbed', language: job.target, src: job.audio_url },
  ]
  return (
    <section className="panel dub" aria-label="Dub a clip">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2>
          <Clapperboard /> Dub clip
        </h2>
        <span className="label">Sarvam Content Studio</span>
      </div>
      <p className="muted">
        Speak the clip in another language with the same voice. Up to 30 seconds. Dub only voices you
        have permission to clone.
      </p>
      <div className="dub-form">
        <div className="field">
          Clip
          <button
            className="secondary"
            disabled={!live || starting || running}
            id="dub"
            title="WAV, MP3, OGG, M4A, MP4, MOV or WebM, up to 10 MB"
            onClick={() => input.current!.click()}
          >
            <Upload />
            <span className="truncate">
              {file ? file.name : spoken ? 'Studio clip · Change' : 'Upload audio or video'}
            </span>
          </button>
        </div>
        <input
          ref={input}
          type="file"
          hidden
          accept="audio/*,video/mp4,video/quicktime,video/webm"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? file)
            e.target.value = ''
          }}
        />
        {file && (
          <Select
            label="Spoken language"
            icon={<Users />}
            choices={[{ value: 'auto', label: 'Detect' }, ...catalog.languages]}
            value={source}
            onChange={setSource}
          />
        )}
        <Select
          label="Dub into"
          icon={<Globe2 />}
          choices={targets}
          value={target}
          onChange={setTarget}
        />
        <button
          className="primary"
          disabled={!live || starting || running || (!file && !spoken)}
          onClick={start}
        >
          {starting || running ? <LoaderCircle className="animate-spin" /> : <Clapperboard />}
          {starting ? 'Uploading…' : running ? 'Dubbing…' : 'Dub clip'}
        </button>
      </div>
      {file && spoken && (
        <button className="quiet" disabled={starting || running} onClick={() => setFile(undefined)}>
          Use the Studio clip instead
        </button>
      )}
      <div role="status" className={'tool-status ' + (live && !running ? 'amber' : '')}>
        {error ||
          (!live && 'Dubbing needs the live API.') ||
          (job?.status === 'failed' && job.step) ||
          (running && job.step + (job.progress ? ' · ' + job.progress + '%' : ''))}
      </div>
      {job?.status === 'completed' && (
        <div className="ab" ref={players}>
          {sides!.map(({ name, language, src }) => (
            <div key={name}>
              <h3 className="flex justify-between">
                <span>
                  {name}
                  {language !== 'auto' && ' · ' + languageName(language)}
                </span>
                {name === 'Dubbed' && (
                  <a
                    className="quiet"
                    href={src!}
                    download={'dub-' + job.target + '.wav'}
                    aria-label="Download the dubbed clip"
                  >
                    <Download />
                  </a>
                )}
              </h3>
              <audio
                controls
                preload="metadata"
                src={src!}
                aria-label={name + ' clip'}
                onPlay={(e) => {
                  // Comparing means hearing one at a time.
                  for (const other of players.current!.querySelectorAll('audio'))
                    if (other !== e.currentTarget) other.pause()
                }}
              />
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
