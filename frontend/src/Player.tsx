import { useEffect, useRef, useState } from 'react'
import {
  AudioLines,
  Check,
  ChevronDown,
  Copy,
  Download,
  Pause,
  Play,
  RotateCcw,
  Timer,
  TriangleAlert,
  Volume2,
  VolumeX,
} from 'lucide-react'
import type { Clip } from './data'

export function CopyButton({
  value,
  label,
  visible,
}: {
  value: string
  label: string
  visible?: boolean
}) {
  const [state, setState] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setState('Copied')
    } catch {
      setState('Copy failed')
      if (visible) window.prompt('Copy bug report', value)
    }
    setTimeout(() => setState(''), 2000)
  }
  return (
    <button
      className={visible ? 'secondary compact' : 'quiet'}
      onClick={copy}
      title={label}
      aria-label={label}
    >
      {state === 'Copied' ? <Check className="mint" /> : <Copy />}
      {state ? <span role="status">{state}</span> : visible && label}
    </button>
  )
}

export function Inspector({ clip }: { clip: Clip }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="inspector">
      <div className="flex items-center gap-2 min-w-0">
        <span className="shrink-0">Request ID</span>
        <code className="truncate select-all" title={clip.request_id}>
          {clip.request_id}
        </code>
        <CopyButton value={clip.request_id} label="Copy request ID" />
      </div>
      <button
        className={'quiet ' + (clip.warnings.length ? 'amber' : '')}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <TriangleAlert /> {clip.warnings.length}{' '}
        {clip.warnings.length === 1 ? 'warning' : 'warnings'}{' '}
        <ChevronDown className={open ? 'rotate-180' : ''} />
      </button>
      {open && (
        <div className="warnings">
          {clip.warnings.length
            ? clip.warnings.map((w, i) => <p key={i}>{w}</p>)
            : 'No warnings for this request.'}
        </div>
      )}
    </div>
  )
}

function Waveform({ src, progress }: { src: string; progress: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const el = canvas.current!
    const ctx = el.getContext('2d')!
    const controller = new AbortController()
    let samples: Float32Array | undefined
    function draw() {
      const w = el.clientWidth
      const h = el.clientHeight
      if (!w || !h) return
      const scale = window.devicePixelRatio
      el.width = w * scale
      el.height = h * scale
      ctx.scale(scale, scale)
      const n = Math.floor(w / 4)
      const peaks = new Float32Array(n)
      if (samples) {
        for (let i = 0; i < samples.length; i++) {
          const bar = Math.floor((i / samples.length) * n)
          peaks[bar] = Math.max(peaks[bar], Math.abs(samples[i]))
        }
      }
      const max = Math.max(0.01, ...peaks)
      const gradient = ctx.createLinearGradient(0, 0, w, 0)
      gradient.addColorStop(0, '#ff8d36')
      gradient.addColorStop(0.55, '#ffc163')
      gradient.addColorStop(1, '#ff963d')
      ctx.fillStyle = gradient
      for (let i = 0; i < n; i++) {
        const height = Math.max(2, (h - 6) * Math.pow(peaks[i] / max, 0.58))
        ctx.beginPath()
        ctx.roundRect((i * w) / n, (h - height) / 2, 2.45, height, 1.2)
        ctx.fill()
      }
    }
    const observer = new ResizeObserver(draw)
    observer.observe(el)
    async function decode() {
      const response = await fetch(src, { signal: controller.signal })
      const buffer = await response.arrayBuffer()
      const context = new OfflineAudioContext(1, 1, 24000)
      const audio = await context.decodeAudioData(buffer)
      if (!controller.signal.aborted) {
        samples = audio.getChannelData(0)
        draw()
      }
    }
    // The native audio element can still play formats unsupported by Web Audio.
    decode().catch(() => {})
    return () => {
      controller.abort()
      observer.disconnect()
    }
  }, [src])
  return (
    <>
      <canvas ref={canvas} />
      <div className="progress" style={{ width: progress * 100 + '%' }} />
    </>
  )
}

function time(s: number) {
  return [Math.floor(s / 60), Math.floor(s % 60)]
    .map((val) => String(val).padStart(2, '0'))
    .join(':')
}

export function Player({ clip, autoPlay }: { clip: Clip; autoPlay?: boolean }) {
  const ref = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [duration, setDuration] = useState(0)
  const [volume, setVolume] = useState(1)
  const [speed, setSpeed] = useState(1)
  const [error, setError] = useState(false)
  useEffect(() => {
    if (!playing) return
    let frame = 0
    function update() {
      setElapsed(ref.current!.currentTime)
      frame = requestAnimationFrame(update)
    }
    update()
    return () => cancelAnimationFrame(frame)
  }, [playing])
  function seek(value: number) {
    ref.current!.currentTime = value
    setElapsed(value)
  }
  function adjustVolume(value: number) {
    ref.current!.volume = value
    setVolume(value)
  }
  const ext = clip.src.startsWith('data:audio/mpeg') || clip.src.endsWith('.mp3') ? 'mp3' : 'wav'
  return (
    <section className="panel player" aria-label="Audio output">
      <div className="flex items-center justify-between player-head">
        <h2>
          <AudioLines /> Audio output{' '}
          {clip.demo && clip.src && <span className="label">Demo clip</span>}
        </h2>
        <div className="flex items-center gap-4">
          {!clip.demo && (
            <span className="badge" title="Synthesis latency">
              <Timer />
              {Math.round(clip.latency_ms)} ms
            </span>
          )}
          {clip.src && (
            <a
              className="quiet"
              href={clip.src}
              download={'voice-' + clip.id + '.' + ext}
              title="Download audio"
              aria-label="Download audio"
            >
              <Download />
            </a>
          )}
        </div>
      </div>
      {!clip.src || error ? (
        <p className="muted px-5 pb-5">
          {clip.demo ? 'No recording for this simulated run.' : 'Recording unavailable.'}
        </p>
      ) : (
        <>
          <audio
            ref={ref}
            src={clip.src}
            autoPlay={autoPlay}
            preload="metadata"
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onTimeUpdate={(e) => setElapsed(e.currentTarget.currentTime)}
            onError={() => setError(true)}
            onLoadedMetadata={(e) =>
              setDuration(Number.isFinite(e.currentTarget.duration) ? e.currentTarget.duration : 0)
            }
          />
          <div className="transport">
            <button
              className="play"
              aria-label={playing ? 'Pause' : 'Play'}
              onClick={() => {
                if (playing) ref.current!.pause()
                else ref.current!.play().catch(() => setError(true))
              }}
            >
              {playing ? (
                <Pause fill="currentColor" />
              ) : (
                <Play fill="currentColor" className="ml-0.5" />
              )}
            </button>
            <div className="timeline">
              <div className="wave">
                <Waveform src={clip.src} progress={duration ? elapsed / duration : 0} />
                <input
                  type="range"
                  aria-label="Seek"
                  min={0}
                  max={duration}
                  step="any"
                  value={elapsed}
                  onChange={(e) => seek(Number(e.target.value))}
                />
              </div>
              <div className="ruler">
                {[0, 1, 2, 3, 4, 5].map((i) => (
                  <span key={i}>{time((duration * i) / 5)}</span>
                ))}
              </div>
            </div>
          </div>
          <div className="controls flex items-center gap-3">
            <button className="quiet" onClick={() => seek(0)} aria-label="Restart" title="Restart">
              <RotateCcw />
            </button>
            <code>
              <span>{time(elapsed)}</span> / {time(duration)}
            </code>
            <div className="flex-1" />
            <label className="speed">
              {speed}×
              <select
                aria-label="Playback speed"
                value={speed}
                onChange={(e) => {
                  const rate = Number(e.target.value)
                  ref.current!.playbackRate = rate
                  setSpeed(rate)
                }}
              >
                {[0.5, 0.75, 1, 1.25, 1.5, 2].map((n) => (
                  <option value={n} key={n}>
                    {n}×
                  </option>
                ))}
              </select>
            </label>
            <button
              className="quiet"
              onClick={() => adjustVolume(volume ? 0 : 1)}
              aria-label={volume ? 'Mute' : 'Unmute'}
            >
              {volume ? <Volume2 /> : <VolumeX />}
            </button>
            <input
              type="range"
              aria-label="Volume"
              value={volume}
              min={0}
              max={1}
              step={0.01}
              onChange={(e) => adjustVolume(Number(e.target.value))}
            />
          </div>
        </>
      )}
      <Inspector clip={clip} />
    </section>
  )
}
