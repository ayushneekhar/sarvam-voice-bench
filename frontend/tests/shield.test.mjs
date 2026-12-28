import assert from 'node:assert/strict'
import { readFileSync, existsSync } from 'node:fs'
import test from 'node:test'
import { preflight } from '../src/shield.ts'
import { verdict } from '../src/data.ts'

import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { FixPreview } from '../src/FixPreview.tsx'
import bugs from '../src/saved/bugs.json'

const fixture = process.argv.slice(2).find(arg => !arg.startsWith('--')) || '../shared/shield_cases.json'
if (existsSync(fixture)) {
  for (const c of JSON.parse(readFileSync(fixture)).cases) {
    test(c.id, () => {
      const result = preflight(c.text, c.language_code)
      assert.equal(result.cleaned, c.cleaned)
      assert.equal(result.changed, c.changed)
      assert.deepEqual(result.fixes, c.fixes)
      assert.deepEqual(result.warnings.map(w => w.rule), c.warning_rules)
      if (c.warnings) assert.deepEqual(result.warnings, c.warnings)
    })
  }
}

test('clean markup without losing comparisons or supported speech cues', () => {
  const raw = '## **Wait** _here_\n- <b>Hi</b> <> <break time="1s"/> [/LAUGH] [GASP] <calm> <happy> [LAUGH] a < b and c > d'
  assert.equal(preflight(raw).cleaned, 'Wait here\nHi <happy> [LAUGH] a < b and c > d')
  assert.deepEqual(preflight('<happy><sad> IND-2026-049 नमस्ते').warnings.map(w => w.rule),
    ['stacked_emotions', 'order_code', 'language_mismatch'])
})

test('WER and a missing leak flag cannot override faults', () => {
  const pass = { status: 'pass', wer: 0 }
  assert.equal(verdict(pass), 'pass')
  for (const fault of [{status: 'fail'}, {missed_entities: ['IND']}, {lost_tags: ['<happy>']}, {tag_leaks: ['[GASP]']}, {postflight: {status: 'fail'}}]) {
    assert.equal(verdict({...pass, ...fault}), 'fail')
  }
  for (const warning of [{status: 'warn'}, {bug_ids: [10]}, {warnings: ['conflict']}]) {
    assert.equal(verdict({...pass, ...warning}), 'warn')
  }
  assert.equal(verdict({wer:0}), 'unknown')
})

function preview(id, language = 'en-IN') {
  const {script} = bugs.bugs.find(b => b.id === id)
  return renderToStaticMarkup(createElement(FixPreview, {script, language}))
}

test('featured tags are escaped and marked only in the original', () => {
  const html = preview(1)
  assert.match(html, /<details class="fix-preview"><summary>.*See Preflight Fix/)
  assert.match(html, /<mark>&lt;calm&gt;<\/mark>/)
  assert.match(html, /<mark>\[GASP\]<\/mark>/)
  assert.match(html, /<p>Welcome back, please take a seat. The lights went out. And then the music started again.<\/p>/)
})

test('featured order codes remain intact with a warning', () => {
  const html = preview(7)
  assert.equal(html.split('IND-2026-049').length, 3)
  assert.doesNotMatch(html, /<mark>/)
  assert.match(html, /leaves codes unchanged/)
})

test('featured Gujarati date is normalized without highlighting unchanged digits', () => {
  const html = preview(12, 'gu-IN')
  assert.match(html, /<mark>૨૦૨૬<\/mark>/)
  assert.match(html, /<mark>2026<\/mark>/)
  assert.doesNotMatch(html, /<mark>350/)
})
