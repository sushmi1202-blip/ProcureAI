import test from 'node:test'
import assert from 'node:assert/strict'
import { netlifyRedirects } from '../../scripts/configure-netlify.mjs'

test('direct API mode needs no proxy rule', () => {
  assert.equal(netlifyRedirects(undefined, 'https://api.example.com'), null)
  assert.throws(() => netlifyRedirects(undefined, undefined))
  assert.throws(() => netlifyRedirects(undefined, 'http://127.0.0.1:8000'))
})

test('same-origin proxy routes API requests to the configured backend', () => {
  assert.equal(netlifyRedirects('https://api.example.com', 'https://demo.netlify.app'),
    '/api/* https://api.example.com/api/:splat 200!\n')
  for (const origin of ['http://api.example.com', 'https://api.example.com/path', 'https://user@api.example.com']) {
    assert.throws(() => netlifyRedirects(origin, 'https://demo.netlify.app'))
  }
  assert.throws(() => netlifyRedirects('https://demo.netlify.app', 'https://demo.netlify.app'))
  assert.throws(() => netlifyRedirects('https://api.example.com', undefined))
})
