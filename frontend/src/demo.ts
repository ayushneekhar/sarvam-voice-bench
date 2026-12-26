import {
  example,
  fallback,
  sampleClip,
  type Analysis,
  type Comparison,
  type JudgeModel,
  type AgentReply,
  type Persona,
  type ProbeCase,
  type ProbeSuite,
  type TurnRequest,
  type BenchmarkRun,
  type Dictation,
  type Direction,
  type Evaluation,
  type ExtractedDocument,
  type Script,
} from './data'
import { compare, spokenText, words } from './diff'

export function simulate(script: Script, index = -1): BenchmarkRun {
  const expected = spokenText(script.text)
  const leaked = index === 3
  const transcript = leaked
    ? 'SIGH ' + expected
    : index % 2 === 0
      ? words(expected).slice(1).join(' ')
      : expected
  const id = 'demo_' + (index < 0 ? Date.now().toString(36) : '8b7af24' + index)
  return {
    ...script,
    suite: index < 0 ? 'community' : leaked ? 'probe' : 'benchmark',
    id,
    request_id: id,
    created_at: new Date(Date.now() - (index + 1) * 185000).toISOString(),
    raw_text: script.text,
    expected_text: expected,
    asr_transcript: transcript,
    wer: compare(words(expected), words(transcript)).rate,
    cer: compare([...expected], [...transcript]).rate,
    leaked_tags: leaked ? ['[SIGH]'] : [],
    tag_leak_detected: leaked,
    tts_latency_ms: 350 + (index + 1) * 23,
    asr_latency_ms: 210 + index * 13,
    warnings: leaked ? ['The sound tag may have been spoken.'] : [],
    audio_url: script.text === example ? sampleClip.src : null,
  }
}
export const demoRuns = () => fallback.presets.map(simulate)

// Recorded answers, shown when the API is offline. The translations are Mayura's, of `example`.
const translated: Record<string, string> = {
  'en-IN': example,
  'hi-IN':
    '<happy> अंदाज़ा लगाइए क्या? आखिरकार हमें मुंबई जाने की टिकट मिल गई! [LAUGH] मुझे अभी भी यकीन नहीं हो रहा है। <whisper> अम्मा को मत बताइए। यह तो हैरानी की बात है।',
  'ta-IN':
    '<happy> என்ன தெரியுமா? கடைசில மும்பை-க்கு டிக்கெட் கிடைச்சிருச்சு! [LAUGH] எனக்கு இன்னும் நம்பவே முடியல. <whisper> அம்மா கிட்ட சொல்லாதீங்க. இது சர்ப்ரைஸ்-ஆ இருக்கே.',
  'bn-IN':
    '<happy> কি জানেন? অবশেষে মুম্বাই-র টিকিট-গুলো পেয়ে গেলাম! [LAUGH] আমি এখনো বিশ্বাস করতে পারছি না। <whisper> মাকে বলবেন না। এটা একটা সারপ্রাইজ।',
  'te-IN':
    '<happy> ఏంటో తెలుసా? ముంబై-కి టికెట్స్ దొరికాయండి! [LAUGH] ఇప్పటికీ నాకు నమ్మశక్యం కావడం లేదు. <whisper> అమ్మతో చెప్పకండి. అది సర్ప్రైజ్.',
  'mr-IN':
    '<happy> काय अंदाज आला? शेवटी आपल्याला मुंबई-ची तिकिट्स मिळाली! [LAUGH] मला अजूनही विश्वास बसत नाही. <whisper> आईला सांगू नका. ही एक सरप्राइज आहे.',
  'gu-IN':
    '<happy> ખબર છે? આર વાહ! મુંબઈના ટિકિટ મળી ગયા! [LAUGH] મને હજુય વિશ્વાસ નથી આવતો. <whisper> અમ્મા ને ના કીધા. આ તો સરપ્રાઈઝ છે.',
  'kn-IN':
    '<happy> ಏನು ಗೊತ್ತಾ? ಕೊನೆಗೆ ನಮಗೆ ಮುಂಬೈ-ಗೆ ಟಿಕೆಟ್ ಸಿಕ್ಕಿದೆ! [LAUGH] ನನಗೆ ಇನ್ನೂ ನಂಬೋಕೆ ಆಗ್ತಿಲ್ಲ. <whisper> ಅಮ್ಮನಿಗೆ ಹೇಳ್ಬೇಡಿ. ಅದೊಂದು ಸರ್‌ಪ್ರೈಸ್.',
  'ml-IN':
    '<happy> എന്താന്ന് അറിയാമോ? മുംബൈയിലേക്കുള്ള ടിക്കറ്റ് കിട്ടി, ഒടുവിൽ! [LAUGH] എനിക്കിപ്പോഴും വിശ്വസിക്കാൻ പറ്റുന്നില്ല. <whisper> അമ്മയോട് പറയരുതേ. അത് ഒരു സർപ്രൈസ് ആണല്ലോ.',
  'pa-IN':
    '<happy> ਪਤਾ ਹੈ ਕੀ? ਆਖਿਰ ਸਾਨੂੰ ਮੁੰਬਈ ਦੇ ਟਿਕਟ ਮਿਲ ਹੀ ਗਏ! [LAUGH] ਮੈਂ ਅਜੇ ਵੀ ਯਕੀਨ ਨਹੀਂ ਕਰ ਸਕਦੀ। <whisper> ਅੰਮਾ ਨੂੰ ਨਾ ਦੱਸਿਓ। ਇਹ ਇੱਕ ਸਰਪ੍ਰਾਈਜ਼ ਹੈ।',
  'od-IN':
    '<happy> କଣ ଜାଣିଛନ୍ତି? ଆମେ ଶେଷରେ ମୁମ୍ବାଇ ଯିବାର ଟିକେଟ୍ ପାଇଗଲୁ! [LAUGH] ମୁଁ ଏବେ ବି ବିଶ୍ୱାସ କରିପାରୁନି। <whisper> ମାଙ୍କୁ କୁହନ୍ତୁ ନାହିଁ। ଏଇଟା ଆଶ୍ଚର୍ଯ୍ୟର କଥା।',
}
export const demoTranslation = (target: string): Direction => ({
  text: translated[target] ?? example,
  language_code: target,
})
export const demoDirection: Direction = {
  text: '<happy> Oh my goodness, my grandson has won the state chess championship! [CRY] <excited> I always knew his hard work would pay off! [GIGGLE] <happy> Let me tell the whole family right away.',
  language_code: 'en-IN',
}
export const demoDictation: Dictation = {
  text: 'So the meeting is at 5:30 tomorrow.',
  transcript: 'um, so the meeting is at, no wait, the meeting is at five thirty tomorrow.',
  language_code: 'en-IN',
}
export const demoDocument: ExtractedDocument = {
  parts: [
    'Scene One\n<happy> Welcome home, my friend! [LAUGH] We waited all day.\n<whisper> Tom & Jerry are asleep.',
  ],
  page_count: 1,
  language_code: 'en-IN',
}
const passed = (id: string, label: string, probability: number) => ({
  id,
  label,
  probability,
  verdict: 'pass' as const,
})
export const demoGate: Evaluation = {
  verdict: 'pass',
  checks: [passed('natural', 'Sounds natural', 0.81), passed('tag_fit', 'Tags fit', 0.85)],
  latency_ms: 0,
}
export const demoMeaning = {
  gate: { ...demoGate, checks: [passed('meaning', 'Meaning kept', 0.95)] },
  similarity: { model: 'embeddinggemma-2', similarity: 0.981 },
}
export function demoComparison(run: BenchmarkRun, model: JudgeModel): Comparison {
  const verdict = (name: string, category: string, reason: string) => ({
    model: name,
    category,
    severity: category === 'none' ? ('none' as const) : ('medium' as const),
    reason,
    latency_ms: 0,
  })
  const [first, second] = run.tag_leak_detected
    ? [
        verdict('sarvam-105b', 'tag_leak', 'The transcript starts with the name of a sound tag.'),
        verdict(model, 'tag_leak', 'A tag was spoken instead of performed.'),
      ]
    : run.wer
      ? [
          verdict('sarvam-105b', 'wrong_words', 'The voice left out the first word.'),
          verdict(model, 'asr_error', 'The first word was probably spoken but not recognised.'),
        ]
      : [
          verdict('sarvam-105b', 'none', 'Every word matches.'),
          verdict(model, 'none', 'The transcript matches the script.'),
        ]
  return { agree: first.category === second.category, primary: first, second_opinion: second }
}
export function demoAnalysis(run: BenchmarkRun): Analysis {
  return {
    summary: run.tag_leak_detected
      ? 'A sound tag was read out loud, which added a word to the transcript.'
      : run.wer
        ? 'The first word of the script is missing from the transcript.'
        : 'The transcript matches the script word for word.',
    causes: run.tag_leak_detected
      ? [run.leaked_tags.join(', ') + ' was spoken instead of performed.']
      : run.wer
        ? ['The opening word may have been spoken too softly to be recognised.']
        : [],
    tag_notes: run.tag_leak_detected ? 'One tag leaked.' : 'No tag leaked.',
    suggested_script: run.leaked_tags
      .reduce((text, tag) => text.replaceAll(tag, ''), run.raw_text)
      .replace(/ {2,}/g, ' ')
      .trim(),
  }
}

export const demoPersonas: Persona[] = [
  {
    id: 'travel',
    name: 'Mira',
    role: 'Travel desk',
    language: 'en-IN',
    system_prompt_summary:
      'Confirms bookings and reads out fares. Listen for changes in tone and numbers.',
    sample_prompts: [
      'Surprise me with the Mumbai tickets!',
      'Read the fare of ₹1,250.50.',
      'Repeat the last reply in a whisper.',
    ],
  },
  {
    id: 'delivery',
    name: 'Arjun',
    role: 'Delivery support',
    language: 'hi-IN',
    system_prompt_summary:
      'Switches between Hindi and English to confirm delivery windows and order codes.',
    sample_prompts: [
      'मेरा order कब आएगा?',
      'Confirm code 0042 in Hinglish.',
      'Say sorry with a sigh.',
    ],
  },
]

function simulatedTrip(script: string, transcript = spokenText(script), tag_leaks: string[] = []) {
  return { transcript, tag_leaks, wer: compare(words(spokenText(script)), words(transcript)).rate }
}

export function demoTurn({ persona_id, message, language, history }: TurnRequest): AgentReply {
  const last = history.at(-1)?.text
  const travel = persona_id === 'travel'
  let reply = translated[language] ?? example
  let transcript: string | undefined
  const leaks: string[] = []
  if (language === 'en-IN') {
    if (/repeat|whisper/i.test(message)) {
      reply = '<whisper> ' + spokenText(last ?? 'The tickets are confirmed.')
      transcript = 'Whisper ' + spokenText(reply)
      leaks.push('<whisper>')
    } else if (/₹|fare/i.test(message)) {
      reply = 'Your total fare is ₹1,250.50.'
      transcript = 'Your total fare is twelve hundred fifty rupees and fifty paise.'
    } else if (message !== demoPersonas[0].sample_prompts[0]) {
      reply =
        (travel ? '<happy> Travel desk' : 'Delivery support') + ' received your message. ' + message
    }
  } else if (language === 'hi-IN') {
    if (/0042/.test(message)) {
      reply = 'आपका delivery code है 0042.'
      transcript = 'आपका डिलीवरी कोड है बयालीस।'
    } else if (/sorry/i.test(message)) {
      reply = '[SIGH] माफ़ कीजिए, आपका order लेट है।'
      transcript = 'Sigh माफ़ कीजिए, आपका order लेट है।'
      leaks.push('[SIGH]')
    } else if (!travel) {
      reply = '<happy> आपका order आज शाम तक आ जाएगा।'
    }
  }
  const llm = 320 + history.length * 12
  const tts = 540 + reply.length * 6
  const asr = 260
  return {
    reply_script: reply,
    audio_url: sampleClip.src,
    ...simulatedTrip(reply, transcript, leaks),
    latencies_ms: { llm, tts, asr, total: llm + tts + asr },
  }
}

function probe(
  category: string,
  language: string,
  script: string,
  note: string,
  transcript?: string,
  leaks?: string[],
): ProbeCase {
  const id = 'demo-' + category.toLowerCase().replaceAll(' ', '-') + '-' + language
  return {
    id,
    category,
    language,
    script,
    note,
    request_id: id,
    clip_url: script === example ? sampleClip.src : undefined,
    ...simulatedTrip(script, transcript, leaks),
  }
}

function suite(
  id: string,
  title: string,
  summary: string,
  avg_tts_ms: number,
  cases: ProbeCase[],
): ProbeSuite {
  return {
    id,
    title,
    summary,
    cases,
    metrics: {
      avg_tts_ms,
      avg_wer: cases.reduce((sum, c) => sum + c.wer, 0) / cases.length,
      leak_count: cases.reduce((sum, c) => sum + c.tag_leaks.length, 0),
    },
  }
}

export const demoSuites = [
  suite('tags', 'Tag Stacking', 'Do adjacent cues change the voice or get spoken aloud?', 1380, [
    probe(
      'Stacked cues',
      'en-IN',
      '<happy> [LAUGH] <whisper> Keep this a secret.',
      'The sound cue appears in the transcript.',
      'Laugh keep this a secret.',
      ['[LAUGH]'],
    ),
    probe('Spaced cues', 'en-IN', example, 'Compare the laugh with the whispered ending.'),
  ]),
  suite('mix', 'Code-Switching', 'Watch for English words written in a local script.', 1240, [
    probe(
      'Hinglish',
      'hi-IN',
      'यार, road trip कल है।',
      'The loanword changes script.',
      'यार, रोड ट्रिप कल है।',
    ),
    probe(
      'Tanglish',
      'ta-IN',
      'நாளைக்கு meeting எத்தனை மணிக்கு?',
      'The English word stays in Latin script.',
    ),
    probe(
      'Benglish',
      'bn-IN',
      'আজ office থেকে তাড়াতাড়ি ফিরব।',
      'A spelling change can raise WER.',
      'আজ অফিস থেকে তাড়াতাড়ি ফিরব।',
    ),
  ]),
  suite('numbers', 'Numbers & ₹ Currency', 'Check units, decimal places and leading zeros.', 990, [
    probe(
      'Rupees',
      'en-IN',
      'The bill comes to ₹850.50 today.',
      'The paise amount is missing.',
      'The bill comes to 850 rupees today.',
    ),
    probe(
      'Order code',
      'hi-IN',
      'आपका कोड है 0042।',
      'Both leading zeros disappeared.',
      'आपका कोड है 42।',
    ),
  ]),
  suite(
    'baseline',
    '11-Language Baseline',
    'The same surprise announcement in each language.',
    1580,
    Object.entries(translated).map(([language, script], i) =>
      probe(
        'Announcement',
        language,
        script,
        i % 3 === 1 ? 'Check the opening word.' : 'All words match.',
        i % 3 === 1 ? spokenText(script).split(' ').slice(1).join(' ') : undefined,
      ),
    ),
  ),
]
