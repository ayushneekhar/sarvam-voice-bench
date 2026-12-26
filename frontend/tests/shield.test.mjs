import assert from 'node:assert/strict'
import { readFileSync, existsSync } from 'node:fs'
import test from 'node:test'
import { preflight } from '../src/shield.ts'
import { verdict } from '../src/data.ts'

const fixture = process.argv[2] || '../shared/shield_cases.json'
if (existsSync(fixture)) {
  for (const c of JSON.parse(readFileSync(fixture)).cases) {
    test(c.id, () => {
      const result = preflight(c.text, c.language_code)
      assert.equal(result.cleaned, c.cleaned)
      assert.equal(result.changed, c.changed)
      assert.deepEqual(result.fixes, c.fixes)
      assert.deepEqual(result.warnings.map(w => w.rule), c.warning_rules)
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
