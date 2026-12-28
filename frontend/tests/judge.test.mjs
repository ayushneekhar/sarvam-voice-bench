import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { loadArchive } from '../src/archive.ts'
import { Benchmark, Repeats, comparisonAudio, validComparison } from '../src/Benchmark.tsx'
import { EarTest, earClips, scoreEarTest } from '../src/EarTest.tsx'
import { Findings } from '../src/Findings.tsx'
import { QuickShield } from '../src/Preflight.tsx'
import { gujaratiYearHint, preflight } from '../src/shield.ts'
import bugs from '../src/saved/bugs.json'
import comparison from '../src/data/comparison.json'
import repeats from '../src/data/repeats.json'

const render = (component, props = {}) => renderToStaticMarkup(createElement(component, props))
const localRecording = src => {
  assert.match(src, /^\/evidence\/.+\.mp3$/)
  assert.ok(existsSync('public' + src), 'Missing ' + src)
}

test('home leads with the playable, annotated buzz and all four featured consequences', () => {
  const home = render(Findings)
  const cards = [...home.matchAll(/<article class="panel hero">([\s\S]*?)<\/article>/g)].map(m => m[1])
  assert.deepEqual(cards.map(card => card.match(/href="#\/bug\/(\d+)"/)[1]), ['13', '1', '7', '12'])
  assert.match(cards[0], /1\.37s of buzz before “What\?!”/)
  assert.match(cards[0], /<audio src="\/evidence\/what.mp3"/)
  assert.match(cards[0], /Buzz before word · WER 0%/)
  assert.match(cards[0], /1\/50 failed/)
  assert.doesNotMatch(cards[0], /Preflight Fix/)
  assert.match(cards[1], /less than calm/)
  assert.match(cards[2], /wrong order code/)
  assert.match(cards[3], /deadline changes from 2026 to .*2-02-26/)
  assert.match(cards[3], /બે હજાર છવ્વીસ/)
  assert.match(home, /href="#\/ear-test"/)
  assert.match(home, /Paste your own line/)
  assert.match(home, /v3 vs Latest TTS &amp; Streaming Benchmark/)
  for (const bug of bugs.bugs) localRecording(bug.audio_url)
})

test('quick text preview uses the local Shield and distinguishes edits from warnings', () => {
  const html = render(QuickShield)
  assert.match(html, /Removed <s>&lt;calm&gt;<\/s>/)
  assert.match(html, /class="mint">Welcome</)
  assert.match(html, /## Hi &lt;b&gt;there&lt;\/b&gt; \[\/LAUGH\]/)
  assert.match(html, /Order #IND-2026/)
  assert.match(html, /૨૦૨૬ બિલ/)
  const code = preflight('Order #IND-2026', '')
  assert.equal(code.changed, false)
  assert.equal(code.warnings[0].rule, 'order_code')
  const bill = preflight('૨૦૨૬ બિલ', '')
  assert.equal(bill.cleaned, '2026 બિલ')
  assert.deepEqual(bill.warnings.map(w => w.rule), ['native_numerals'])
  assert.deepEqual(preflight('બિલ 2026, 2026. 26/12/2025 1999.50', 'gu-IN').warnings.map(w => w.rule), ['gujarati_year'])
  assert.match(gujaratiYearHint(bill.original, bill.cleaned), /બે હજાર છવ્વીસ/)
  assert.equal(gujaratiYearHint('ઓર્ડર #IND-2026', 'ઓર્ડર #IND-2026'), undefined)
})

test('the first listening round is blind and has five distinct local recordings', () => {
  const html = render(EarTest)
  assert.match(html, /Play clip 1/)
  assert.match(html, /Sounds Clean/)
  assert.match(html, /Broken Audio/)
  assert.match(html, /Press play first to unlock your verdict/)
  assert.doesNotMatch(html, /\d+\.\d+% WER|Bug #|1\.37s|Correct ·|Clean audio|stand-up/)
  assert.equal(new Set(earClips.map(c => c.src)).size, 5)
  for (const clip of earClips) localRecording(clip.src)
})

test('ear score counts a zero-WER buzz and clean Hinglish against the word-error rule', () => {
  const clips = [...earClips].reverse()
  const answers = clips.map(c => c.broken)
  assert.equal(clips.find(c => c.src.endsWith('/what.mp3')).wer, 0)
  assert.deepEqual(scoreEarTest(clips, answers), {correct: 5, baseline: 3, verdict: 'Your ear beat WER!'})
  answers[1] = !answers[1]
  assert.deepEqual(scoreEarTest(clips, answers), {correct: 4, baseline: 3, verdict: 'Your ear beat WER!'})
  assert.equal(scoreEarTest(clips, clips.map(c => c.wer > 0)).verdict, 'You tied WER.')
  assert.equal(scoreEarTest(clips, clips.map(c => !c.broken)).verdict, 'WER won this round.')
})

test('all A/B scenarios point at distinct local audio even without the clips API', () => {
  assert.ok(validComparison(comparison))
  const recordings = comparison.benchmark1_comparisons.flatMap(row =>
    [comparisonAudio(row.baseline), comparisonAudio(row.latest)])
  assert.equal(new Set(recordings).size, 18)
  recordings.forEach(localRecording)
  const html = render(Benchmark, {comparison})
  assert.match(html, /Play bulbul:v3/)
  assert.match(html, /Play Latest TTS/)
  assert.match(html, /2,128 ms/)
  assert.match(html, /207 ms/)
  assert.match(html, /WebSocket error 400/)
  assert.match(html, /33 ms/)
  assert.match(html, /−87\.8%.*across 3 calls/)
})

test('static repeat evidence includes the original, converted and spoken Gujarati years', () => {
  const html = render(Repeats, {repeats})
  for (const count of ['1/50', '50/50', '34/50', '20/20', '0/20']) {
    assert.ok(html.includes(count + ' failed'))
  }
  for (const clip of Object.values(repeats.bug12_clips)) {
    localRecording(clip.audio_url)
    assert.ok(html.includes(clip.audio_url))
  }
})

test('repeat badges use actual failures and sample sizes, including zero failures', () => {
  const trial = (failures, trials) => ({id: String(trials), bug_id: 12, title: 'Gujarati year',
    models: {'Latest TTS': {trials, failures}, 'bulbul:v3': {trials:10, failures:3}}})
  assert.equal(render(Repeats), '')
  assert.equal(render(Repeats, {repeats: {cases:[trial(0, 0), trial(12, 5)]}}), '')
  const html = render(Repeats, {repeats: {cases: [trial(42, 50), trial(0, 20)]}})
  assert.match(html, /42\/50/)
  assert.match(html, /0\/20/)
  assert.doesNotMatch(html, /3\/10/)
  assert.match(html, /href="#\/bug\/12"/)
})

test('both archives survive network errors, 404s, static HTML and empty JSON', async t => {
  const fetch = t.mock.method(globalThis, 'fetch')
  for (const respond of [
    () => { throw new TypeError('Offline') },
    () => new Response('Missing', {status:404}),
    () => new Response('<!doctype html><title>App</title>'),
    () => Response.json({}),
  ]) {
    fetch.mock.mockImplementation(respond)
    assert.equal(await loadArchive('findings/bugs', bugs, d => !!d.bugs?.length), bugs)
    assert.equal(await loadArchive('findings/comparison', comparison, validComparison), comparison)
  }
})

test('valid comparison API results replace the bundled data, including repeat studies', async t => {
  const data = {comparison, repeats:{cases:[{id:'buzz', bug_id:13, title:'Buzz', models:{'Latest TTS':{failures:7, trials:50}}}]}}
  const fetch = t.mock.method(globalThis, 'fetch', () => Response.json(data))
  const result = await loadArchive('findings/comparison', {comparison, repeats}, validComparison)
  assert.equal(fetch.mock.calls[0].arguments[0], '/api/findings/comparison')
  assert.deepEqual(result.repeats, data.repeats)
  assert.match(render(Benchmark, result), /7\/50 failed/)
})

test('bug detail view surfaces the 50x repeat study and cross-model baselines', () => {
  const bug7 = render(Findings, {id: 7})
  assert.match(bug7, /50× Repeat Study/)
  assert.match(bug7, /34\/50/)
  assert.match(bug7, /bulbul:v4-flash/)
  assert.match(bug7, /1\/10/)
  assert.match(bug7, /54\.2–79\.2%/)

  const bug12 = render(Findings, {id: 12})
  assert.match(bug12, /50\/50/)
  assert.match(bug12, /20\/20/)
  assert.match(bug12, /0\/20/)
  assert.match(bug12, /\/evidence\/bug12-before\.mp3/)
  assert.match(bug12, /\/evidence\/bug12-after\.mp3/)
  assert.match(bug12, /\/evidence\/bug12-words\.mp3/)

  const bug3 = render(Findings, {id: 3})
  assert.doesNotMatch(bug3, /50× Repeat Study/)
})
