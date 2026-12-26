import { ArrowUpRight } from 'lucide-react'
import { Cowork } from './Cowork'
import { demoDocument } from './demo'
import { Unbroken } from './Player'

// Published results from FINDINGS.md, the meaning checks and the multilingual audit.
// Only format and duration are public for the private, expiring dub.
const products = [
  ['Bulbul', 'synthesize', 'Synthesize speech', 'All four unsupported tags became speech. The API returned zero warnings.'],
  ['Saaras', 'stress', 'Run a stress test', 'Six of eleven baseline scripts matched exactly. Mean WER was 3.3%.'],
  ['Mayura', 'translate', 'Translate a script', 'Tamil and Bengali translations kept the payment amount and OTP but lost <happy> and [LAUGH].'],
  ['Sarvam 105B', 'direct', 'Direct a script', 'The dialogue model wrote [/happy] in a reply. The agent removed it before synthesis.'],
  ['Dictate', 'dictate', 'Dictate a script', 'Gujarati year ૨૦૨૬ became the calendar date “2-02-26” after dictation.'],
  ['Document AI', 'import', 'Import a document', demoDocument.page_count + ' page extracted · ' + demoDocument.parts[0]],
  ['Prism', 'quality', 'Check quality', 'Changing the meeting from five to nine dropped the meaning score to 3%.'],
  ['Token Factory', 'opinion', 'Compare judges', 'Embedding similarity was 0.948 for the same meeting time change. Two judges agreed in one of four trials.'],
  ['Content Studio', 'dub', 'Dub a clip', 'Completed dub · 4.92 s stereo WAV, 44.1 kHz, 24-bit PCM. Audio stays private.'],
  ['Voice Agents', 'agent', 'Open Voice Agent', 'Support Agent’s first reply took 3.12 s to write and speak. Number formatting drove WER to 42.9%.'],
  ['Cowork', 'cowork', 'Connect Cowork', 'Two tools verified over HTTPS with the MCP client · run_voice_qa_audit and read_findings.'],
]
export function Products({open}: {open: (target: string) => void}) {
  return <>
    <div className="products">
      {products.map(([name,target,action,result],i) => <article className="panel" key={target}>
        <h2><code>{String(i+1).padStart(2,'0')}</code>{name}</h2>
        <p><Unbroken text={result}/></p>
        <button className="quiet" onClick={() => open(target)}>{action} <ArrowUpRight/></button>
      </article>)}
    </div>
    <Cowork/>
  </>
}
