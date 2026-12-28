import { useState } from 'react'
import { ArrowLeft, AudioLines, Check, CircleCheck, Headphones, Play, RotateCcw, X } from 'lucide-react'
import { Recording } from './Player'
import { percent } from './RoundTrip'
import savedBugs from './saved/bugs.json'
import examples from './saved/examples.json'

const buzz = savedBugs.bugs.find(b => b.id === 13)!
const hinglish = savedBugs.bugs.find(b => b.id === 15)!
const pause = examples.pairs.find(p => p.id === 'shield-ssml-break')!
const closing = examples.pairs.find(p => p.id === 'shield-closing-tag')!

export const earClips = [
  {src: buzz.audio_url, wer: buzz.wer, broken: true,
    detail: 'A 1.37s buzz comes before “What?!” The transcript got the word right and missed the noise.'},
  {src: closing.after_audio_url, wer: closing.after_wer, broken: false,
    detail: 'Shield removed the closing laugh tag. The voice goes straight from “asleep” to “now we can talk.”'},
  {src: pause.before_audio_url, wer: pause.before_wer, broken: true,
    detail: 'The voice reads a pause tag aloud. The extra words outnumber the three words in “Wait for it,” pushing WER above 100%.'},
  {src: hinglish.audio_url, wer: hinglish.wer, broken: false,
    detail: 'The Hinglish sounds clean. Saaras wrote “standup” as “stand-up.” Adjusted WER is 0%.'},
  {src: pause.after_audio_url, wer: pause.after_wer, broken: false,
    detail: 'Shield removed the pause tag. Only “Wait for it” remains.'},
]

function shuffle() {
  const clips = [...earClips]
  for (let i = clips.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[clips[i], clips[j]] = [clips[j], clips[i]]
  }
  return clips
}

export function scoreEarTest(clips: typeof earClips, answers: boolean[]) {
  const correct = answers.filter((answer, i) => answer === clips[i].broken).length
  const baseline = clips.filter(clip => (clip.wer > 0) === clip.broken).length
  const verdict = correct > baseline ? 'Your ear beat WER!' : correct === baseline ? 'You tied WER.' : 'WER won this round.'
  return {correct, baseline, verdict}
}

export function EarTest() {
  const [clips, setClips] = useState(shuffle)
  const [index, setIndex] = useState(0)
  const [played, setPlayed] = useState(false)
  const [answers, setAnswers] = useState<boolean[]>([])
  const clip = clips[index]
  const answered = answers.length > index
  const right = answers[index] === clip.broken
  const done = answers.length === clips.length
  const score = scoreEarTest(clips, answers)

  function next() {
    setPlayed(false)
    if (done) {
      setClips(shuffle())
      setIndex(0)
      setAnswers([])
    } else {
      setIndex(index + 1)
    }
  }

  return <section className="ear-test">
    <a className="quiet" href="#/"><ArrowLeft/> All findings</a>
    <div>
      <div className="eyebrow"><Headphones/>Blind listening · About 30 seconds</div>
      <h1>Can Your Ear Beat WER?</h1>
      <p>Listen for a buzz or a tag read aloud. Laughter, whispers and switching languages are intentional.</p>
    </div>
    <div className="panel ear-round">
      <div className="ear-status">
        <strong aria-live="polite">Clip {index + 1} of {clips.length}</strong>
        <div className="ear-steps" aria-label={score.correct + ' correct so far'}>
          {clips.map((item, i) => <span key={item.src} className={
            i < answers.length ? (answers[i] === item.broken ? 'badge' : 'badge fail') : i === index ? 'badge review' : 'badge neutral'
          }>{i >= answers.length ? i + 1 : answers[i] === item.broken ? <Check aria-label="Correct"/> : <X aria-label="Incorrect"/>}</span>)}
        </div>
      </div>
      <div onPlayingCapture={() => setPlayed(true)}>
        <Recording key={index} label={'clip ' + (index + 1)} src={clip.src} autoPlay={index > 0}/>
      </div>
      {!answered && <>
        <div className="ear-choices">
          <button className="secondary" disabled={!played} onClick={() => setAnswers([...answers, false])}>
            <CircleCheck/>Sounds Clean
          </button>
          <button className="secondary" disabled={!played} onClick={() => setAnswers([...answers, true])}>
            <AudioLines/>Broken Audio
          </button>
        </div>
        {!played && <p className="muted text-center">Press play first to unlock your verdict.</p>}
      </>}
      <div role="status" aria-atomic="true">
        {answered && <>
          <div className="ear-reveal">
            <strong className={right ? 'mint' : 'amber'}>{right ? 'Correct' : 'Missed it'} · {clip.broken ? 'Broken audio' : 'Clean audio'}</strong>
            <code>{percent(clip.wer)} WER</code>
          </div>
          <p>{clip.detail}</p>
          {done && <div className="ear-score">
            <h2>{score.correct}/{clips.length} — {score.verdict}</h2>
            <p>The rule “flag any word error” scored {score.baseline}/{clips.length}. It missed the buzz and flagged clean Hinglish.</p>
          </div>}
        </>}
      </div>
      {answered && <div className="ear-done-actions">
        <button className="primary" autoFocus onClick={next}>
          {done ? <><RotateCcw/>Play again</> : <><Play fill="currentColor"/>Play next clip</>}
        </button>
        {done && <>
          <a className="secondary compact" href="#/bug/13">Inspect 0%-WER buzz</a>
          <a className="secondary compact" href="#/studio">Try Preflight Shield</a>
        </>}
      </div>}
    </div>
    <p className="muted">Word error rate (WER) measures how much the transcript differs from the script. Your opponent marks any score above 0% as broken.</p>
  </section>
}
