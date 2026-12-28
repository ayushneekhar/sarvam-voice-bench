import type { Fix, ShieldResult } from './evidence'

// Same order and token boundaries as backend/app/shield.py. Keep regexes off the keystroke path.
const emotions = ['happy', 'sad', 'angry', 'excited', 'whisper', 'fear', 'shout']
const supported = new Set([...emotions.map(tag => '<' + tag + '>'), '[laugh]', '[sigh]', '[cough]', '[cry]', '[giggle]'])
const html = new Set(('a abbr b big blockquote body br center code dd del div dl dt em font footer h1 h2 h3 h4 h5 h6 ' +
  'head header hr html i img ins kbd li mark ol p pre q s section small span strike strong sub ' +
  'sup table tbody td th thead tr tt u ul').split(' '))
const breaks = new Set('br div dd dl dt h1 h2 h3 h4 h5 h6 hr li ol p td th tr ul'.split(' '))
const cut = '\ue000'
const word = /[\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f]/u
const angle = /<(\/?)(\p{L}[^\s<>\[\]\/=,;@.()"'\\]{0,30})(?:(?:\s+[\p{L}\p{N}_:-]+\s*=\s*(?:"[^"<>]*"|'[^'<>]*'|[^\s"'<>/]+))+|\s+\p{L}{2,30})?\s*\/?>/gu
const bracket = /(?<![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f\]])\[\s*(\/?)\s*\p{L}[^\s<>\[\]\/=,;@.()"'\\]{1,30}(?:[ \t]+[^\s\p{Nd}<>\[\]\/=,;@.()"'\\]{1,30}){0,2}\s*\]/gu
const markdown = [
  /^[ \t]*(?:\x60{3}|~~~)[ \t]*[\p{L}\p{N}_]*[ \t]*$/gmu,
  /^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$/gm,
  /^[ \t]{0,3}#{1,6}[ \t]+(?=\S)/gm,
  /^[ \t]*[-*+•][ \t]+(?=\S)/gm,
  /!?\[([^\[\]\n]{1,200})\]\([^()\s]{1,300}\)/g,
  /(?<![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f*])\*\*(?=[^\s*]|\*[^\s*])((?:[^*\n]|\*(?!\*)|\*(?=\*\*(?!\*)))+?)(?<=\S)\*\*(?!\*)/gu,
  /(?<![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f])__(?=[^\s_]|_[^\s_])((?:[^_\n]|_(?!_)|_(?=__(?!_)))+?)(?<=\S)__(?![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f])/gu,
  /(?<![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f*])\*(?=[^\s*])([^*\n]*?)(?<=\S)\*(?![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f*])/gu,
  /(?<![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f])_(?=[^\s_])([^_\n]*?)(?<=\S)_(?![\p{L}\p{N}_\u0900-\u0963\u0966-\u0d7f])/gu,
  /~~(?=[^\s~])([^~\n]+?)(?<=\S)~~/g,
  /\x60([^\x60\n]+)\x60/g,
]
const gap = /([ \t]*)(?:\ue000[ \t]*)*\ue000([ \t]*)(?=($|[\n,.!?;:।॥])?)/g
const emotion = '<(?:' + emotions.join('|') + ')>'
const stacked = new RegExp(emotion + '(?:\\s*' + emotion + ')+', 'gi')
const code = /(?<![A-Za-z0-9-])(?:#(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*\d)[A-Z0-9]+(?:-[A-Z0-9]+)*|(?=[A-Z0-9-]*\d[A-Z0-9-]*\d[A-Z0-9-]*\d)[A-Z]{2,}[A-Z0-9]*(?:-[A-Z0-9]+)*)(?![A-Za-z0-9])/g
const upi = /(?<![A-Za-z0-9._-])[A-Za-z0-9][A-Za-z0-9._-]{1,60}@[A-Za-z]{2,30}(?![A-Za-z0-9.@-]*[A-Za-z0-9])/g
const nativeDigits = Array.from('०০੦૦୦௦౦೦൦', zero =>
  Array.from({length: 10}, (_, n) => String.fromCharCode(zero.charCodeAt(0) + n)).join('')).join('')
const nativeRuns = new RegExp('[' + nativeDigits + ']+', 'g')

export function gujaratiYearHint(original: string, cleaned: string) {
  if (!/\p{Script=Gujarati}/u.test(original)) return
  const year = cleaned.match(/(?<![\d.,/:-])(?:19|20)\d\d(?![\d/:-]|[.,]\d)/)?.[0]
  if (!year) return
  const example = year === '2026' ? ' as “બે હજાર છવ્વીસ”' : ' in words'
  return 'If ' + year + ' is a year, write it' + example + '. The voice can still read the digits separately.'
}

const scripts: Record<string, [string, RegExp]> = {
  'hi-IN': ['Hindi', /[\u0900-\u0963\u0966-\u097f]/],
  'mr-IN': ['Marathi', /[\u0900-\u0963\u0966-\u097f]/],
  'bn-IN': ['Bengali', /[\u0980-\u09ff]/],
  'pa-IN': ['Punjabi', /[\u0a00-\u0a7f]/],
  'gu-IN': ['Gujarati', /[\u0a80-\u0aff]/],
  'od-IN': ['Odia', /[\u0b00-\u0b7f]/],
  'ta-IN': ['Tamil', /[\u0b80-\u0bff]/],
  'te-IN': ['Telugu', /[\u0c00-\u0c7f]/],
  'kn-IN': ['Kannada', /[\u0c80-\u0cff]/],
  'ml-IN': ['Malayalam', /[\u0d00-\u0d7f]/],
}

export function preflight(original: string, language = 'en-IN'): ShieldResult {
  const start = performance.now()
  const fixes: Fix[] = []
  const warnings: ShieldResult['warnings'] = []
  function fix(rule: string, before: string, after = '') {
    fixes.push({rule, before: before.trim(), after})
    return after || cut
  }
  let cleaned = original
  for (const pattern of markdown) {
    cleaned = cleaned.replace(pattern, (before, capture) =>
      fix('markdown', before, typeof capture === 'string' ? capture : ''))
  }
  const lowered = cleaned.toLowerCase()
  cleaned = cleaned.replace(angle, (tag, close, name, index) => {
    if (supported.has(tag.toLowerCase())) return tag
    name = name.toLowerCase()
    if (html.has(name)) {
      if (name.length === 1 && index && word.test(cleaned[index - 1]) && !close && !lowered.includes('</' + name + '>')) return tag
      const removed = fix('html', tag)
      return breaks.has(name) ? ' ' + removed + ' ' : removed
    }
    return fix(close ? 'closing_tag' : 'unsupported_tag', tag)
  }).replace(/<\s*\/?\s*>/g, tag => fix('html', tag))
    .replace(bracket, (tag, close) => supported.has(tag.toLowerCase()) ? tag : fix(close ? 'closing_tag' : 'unsupported_tag', tag))
  if (fixes.length) {
    cleaned = cleaned.replace(gap, (_, left, right, end, index) =>
      (left || right) && end === undefined && index && cleaned[index - 1] !== '\n' ? ' ' : '').trim()
  }
  cleaned = cleaned.replace(nativeRuns, before =>
    fix('normalized_native_numerals', before, Array.from(before, digit => nativeDigits.indexOf(digit) % 10).join('')))
  const pairs = new Set(fixes.filter(f => f.rule === 'normalized_native_numerals').map(f => f.before + ' → ' + f.after))
  if (pairs.size) warnings.push({
    rule: 'native_numerals', message: 'Native digits were converted: ' + [...pairs].join(', ') + '. Check how they are read.',
  })
  if (language === 'gu-IN') {
    const years = cleaned.match(/(?<![\p{Nd}.,/:-])(?:19|20)\p{Nd}{2}(?![\p{Nd}/:-]|[.,]\p{Nd})/gu)
    for (const year of new Set(years)) warnings.push({
      rule: 'gujarati_year', message: year + ': the voice reads Gujarati years digit by digit, also in these digits. Write the year in words.',
    })
  }
  for (const match of cleaned.match(stacked) ?? []) warnings.push({
    rule: 'stacked_emotions', message: 'Only the last of ' + match.match(/<[^>]+>/g)?.join(' ') + ' is performed. Keep one per sentence.',
  })
  for (const id of new Set(cleaned.match(code))) warnings.push({rule:'order_code',message:id + ': letters in codes can be swapped or added. Check the audio, or show it.'})
  for (const id of new Set(cleaned.match(upi))) warnings.push({rule:'upi_id',message:id + ': letters in UPI IDs can be added. Check the audio, or show it.'})
  const words = cleaned.replace(/<[^<>\n]*>|\[[^\[\]\n]*\]/g, ' ')
  const script = scripts[language]
  if (language === 'en-IN' && /[\u0900-\u0963\u0966-\u0d7f]/.test(words))
    warnings.push({rule:'language_mismatch',message:'This has Indic script but is sent as en-IN, so its numbers are read in English.'})
  else if (script && /\p{L}/u.test(words) && !script[1].test(words))
    warnings.push({rule:'language_mismatch',message:'This has no ' + script[0] + ' script but is sent as ' + language + ', so its numbers are read in ' + script[0] + '.'})
  return {original, cleaned, changed: original !== cleaned, fixes, warnings, elapsed_ms: performance.now() - start}
}

// Compile each expression before the first keystroke, including the Unicode paths.
for (const language of ['en-IN','hi-IN']) {
  preflight('## **Welcome** [GASP] _home_ <b>today</b> <> [/LAUGH] <break/> नमस्ते',language)
}
