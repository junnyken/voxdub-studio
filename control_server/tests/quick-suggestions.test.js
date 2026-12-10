'use strict'
const { setTestEnv, startDb, stopDb, clearDb } = require('./helpers/db')
setTestEnv()
const { test, before, after, beforeEach } = require('node:test')
const assert = require('node:assert/strict')
const Fastify = require('fastify')
const Device = require('../src/models/Device')
const Quote = require('../src/models/QuickSuggestionQuote')
const Reservation = require('../src/models/QuickReservation')
const Ledger = require('../src/models/CreditLedger')
const config = require('../src/services/config.service')
const service = require('../src/services/quick-suggestion.service')
const reservations = require('../src/services/quick-reservation.service')
const gateway = require('../src/services/ai-gateway.service')
const contract = require('../src/services/quick-execution-contract')
const { signToken } = require('../src/services/device.service')
let app, headers, r, calls, behavior
const fp = 'a'.repeat(64)
const prepare = gateway.prepareQuick
before(async () => {
  await startDb(); await Promise.all([Device.init(), Quote.init(), Reservation.init(), Ledger.init()])
  app = Fastify({ logger: false })
  await app.register(require('../src/routes/quick-suggestions'), { prefix: '/v1/ai' }); await app.ready()
  // Only the provider boundary is mocked. Wallet, quotes, quota and HTTP are real.
  gateway.prepareQuick = async () => async request => { calls++; return behavior(request) }
})
after(async () => { gateway.prepareQuick = prepare; await app.close(); await stopDb() })
beforeEach(async () => {
  await clearDb(); config.invalidate(); calls = 0
  const d = await Device.create({ fingerprint: fp, balance: 100 })
  headers = { authorization: `Bearer ${signToken(d)}` }
  await config.set(service.ENABLED, true); await config.set(service.PRICE, 7)
  await config.set('ai.quick_suggestions.daily_limit', 8)
  r = { task: 'quick_template_suggestions', user_id: fp, base_revision: 0,
    base_project_sha256: 'b'.repeat(64), kinds: ['order', 'text'],
    scope: { mode: 'metadata-only', text: { headline: 'Hello', cta: 'Welcome' },
      media: [{ id: 'one', sha256: 'c'.repeat(64), kind: 'image' }, { id: 'two', sha256: 'd'.repeat(64), kind: 'video' }] } }
  commit()
  behavior = () => ({ content: JSON.stringify({ suggestions: [{ id: 'reuse', kind: 'text', reason: contract.REASON,
    evidence_refs: ['text:cta'], patch: { field: 'headline', before: 'Hello', after: 'Welcome' } }] }) })
})
function commit() { delete r.input_sha256; r.scope_sha256 = contract.hash(r.scope); r.input_sha256 = contract.hash(r) }
const binding = () => Object.fromEntries(['task', 'user_id', 'input_sha256', 'scope_sha256', 'kinds'].map(k => [k, r[k]]))
const post = (path, payload, h = headers) => app.inject({ method: 'POST', url: '/v1/ai/' + path, headers: h, payload })
async function quoted(jobId = 'job-1') {
  const res = await post('quick-suggestion-quotes', binding()); assert.equal(res.statusCode, 200, res.body)
  const q = res.json()
  assert.equal(q.priceVox, q.maxChargeVox)
  return { request: structuredClone(r), quoteId: q.quoteId,
    consent: { consentId: 'consent-' + jobId, jobId, accepted: true, quote_sha256: contract.hash(q) } }
}
const balance = async () => (await Device.findOne({ fingerprint: fp })).balance
const marker = async () => (await Device.findOne({ fingerprint: fp }).select('+quickWalletOps').lean()).quickWalletOps[0]
test('authenticated route and status cannot read another wallet', async () => {
  const b = await quoted(); await post('quick-suggestions', b)
  assert.equal((await post('quick-suggestion-status', { jobId: b.consent.jobId }, {})).statusCode, 401)
  const d = await Device.create({ fingerprint: 'e'.repeat(64) })
  assert.equal((await post('quick-suggestion-status', { jobId: b.consent.jobId }, { authorization: 'Bearer ' + signToken(d) })).statusCode, 404)
  assert.equal((await post('quick-suggestion-status', { jobId: b.consent.jobId, release: true })).statusCode, 400)
})
test('actual app registers authenticated routes', async () => {
  const real = await require('../src/app').build({ mongo: false, logger: false })
  try { for (const path of ['quick-suggestions', 'quick-suggestion-quotes', 'quick-suggestion-status']) {
    assert.equal((await real.inject({ method: 'POST', url: '/v1/ai/' + path, payload: {} })).statusCode, 401)
  } } finally { await real.close() }
})
test('off/invalid price/credit disabled never dispatch', async () => {
  const b = await quoted()
  await config.set(service.ENABLED, false)
  assert.equal((await post('quick-suggestions', b)).json().code, 'QUICK_UNAVAILABLE')
  await config.set(service.ENABLED, true)
  for (const price of [null, '7', -1, .5, Number.MAX_SAFE_INTEGER + 1]) {
    await config.set(service.PRICE, price)
    assert.equal((await post('quick-suggestion-quotes', binding())).json().code, 'QUICK_PRICE_UNAVAILABLE')
  }
  await config.set(service.PRICE, 7); await config.set('credit.enabled', false)
  assert.equal((await post('quick-suggestions', b)).json().code, 'QUICK_UNAVAILABLE')
  assert.equal(calls, 0); assert.equal(await balance(), 100)
})
test('real metadata commitment, privacy, crop, identity, consent reject before debit', async () => {
  const b = await quoted()
  const variations = [
    { ...b, request: { ...b.request, scope: { ...r.scope, path: '/private' } } },
    { ...b, request: { ...r, input_sha256: '0'.repeat(64) } },
    { ...b, request: { ...r, scope_sha256: '0'.repeat(64) } },
    { ...b, request: { ...r, kinds: ['crop'] } },
    { ...b, request: { ...r, user_id: 'other' } },
    { ...b, consent: { ...b.consent, accepted: false } },
    { ...b, consent: { ...b.consent, extra: true } },
  ]
  for (const v of variations) assert.ok((await post('quick-suggestions', v)).statusCode >= 400)
  assert.equal(calls, 0); assert.equal(await balance(), 100)
})
test('concurrent same consent sends once, exact receipt survives off/expiry and status replay', async () => {
  const b = await quoted()
  const results = await Promise.all(Array.from({ length: 12 }, () => post('quick-suggestions', b)))
  assert.ok(results.every(res => res.statusCode === 200), results.map(x => x.body).join('\n'))
  assert.equal(calls, 1); assert.equal(await balance(), 93)
  const completed = (await post('quick-suggestion-status', { jobId: 'job-1' })).json()
  assert.equal(completed.status, 'completed'); assert.equal(completed.creditCharged, 7)
  assert.equal(completed.maxChargeVox, 7); assert.equal(completed.response.creditCharged, 7)
  await Quote.deleteMany({}); await config.set(service.ENABLED, false)
  assert.deepEqual((await post('quick-suggestions', b)).json(), completed)
  assert.equal((await post('quick-suggestions', { ...b, consent: { ...b.consent, consentId: 'changed' } })).json().code, 'QUICK_JOB_CONFLICT')
  assert.equal(calls, 1)
})
test('postclaim timeout, provider refusal and invalid output remain durable unknown, no refund/retry', async () => {
  for (const [i, fn] of [() => { throw Error('timeout private') }, () => ({ content: '{"bad":1}' }), () => ({ content: JSON.stringify({ suggestions: [{ id: 'lie', kind: 'text', reason: contract.REASON, evidence_refs: ['text:cta'], patch: { field: 'headline', before: 'Hello', after: 'invented claim' } }] }) })].entries()) {
    behavior = fn
    const b = await quoted('unknown-' + i)
    const res = (await post('quick-suggestions', b)).json()
    assert.equal(res.status, 'usage_unknown'); assert.equal(res.creditCharged, null)
    assert.equal((await post('quick-suggestions', b)).json().status, 'usage_unknown')
    assert.equal((await reservations.release(fp, b.consent.jobId)).changed, false)
  }
  assert.equal(calls, 3); assert.equal(await balance(), 79)
})
test('injected lost claim projection acknowledgement never invokes provider; status reconciles only', async () => {
  const b = await quoted(); const original = Reservation.updateOne
  Reservation.updateOne = function(filter, update, opts) {
    if (update.$set.state === 'dispatch_claimed') throw Error('claim projection failed')
    return original.call(this, filter, update, opts)
  }
  try {
    assert.equal((await post('quick-suggestions', b)).json().status, 'usage_unknown')
  } finally { Reservation.updateOne = original }
  assert.equal(calls, 0); assert.equal((await marker()).state, 'usage_unknown')
  assert.equal((await post('quick-suggestion-status', { jobId: 'job-1' })).json().creditCharged, null)
  assert.equal((await post('quick-suggestions', b)).json().status, 'usage_unknown')
})
test('injected result projection failure returns durable actual result without redispatch', async () => {
  const b = await quoted(); const original = Reservation.updateOne
  Reservation.updateOne = function(filter, update, opts) {
    if (update.$set.state === 'result') throw Error('result projection failed')
    return original.call(this, filter, update, opts)
  }
  try { assert.equal((await post('quick-suggestions', b)).json().status, 'completed') }
  finally { Reservation.updateOne = original }
  assert.equal((await post('quick-suggestion-status', { jobId: 'job-1' })).json().creditCharged, 7)
  assert.equal(calls, 1)
})
test('predispatch rejection releases exact original reservation', async () => {
  const b = await quoted(); const original = reservations.claimDispatch
  reservations.claimDispatch = async () => { throw Error('predispatch') }
  try { assert.equal((await post('quick-suggestions', b)).json().status, 'released') }
  finally { reservations.claimDispatch = original }
  assert.equal(calls, 0); assert.equal(await balance(), 100)
  assert.equal((await post('quick-suggestions', b)).json().status, 'released')
})
test('quota atomic at concurrent boundary; zero/unsafe/missing quota fail closed', async () => {
  for (const limit of [null, 0, -1, .5, 129]) {
    await config.set('ai.quick_suggestions.daily_limit', limit)
    assert.equal((await post('quick-suggestions', await quoted('bad-' + String(limit).replace('.', '_')))).json().code, 'QUICK_QUOTA_UNAVAILABLE')
  }
  await config.set('ai.quick_suggestions.daily_limit', 1)
  const a = await quoted('a'), b = await quoted('b')
  const results = await Promise.all([post('quick-suggestions', a), post('quick-suggestions', b)])
  assert.deepEqual(results.map(x => x.statusCode).sort(), [200, 429]); assert.equal(calls, 1)
})
test('price changed, expiry, insufficient balance and unsafe cap never dispatch', async () => {
  const b = await quoted()
  await config.set(service.PRICE, 8)
  assert.equal((await post('quick-suggestions', b)).json().code, 'QUICK_INVALID_CAP')
  await config.set(service.PRICE, 7)
  await Quote.updateOne({ quoteId: b.quoteId }, { $set: { maxChargeVox: 8 } })
  assert.equal((await post('quick-suggestions', b)).json().code, 'QUICK_INVALID_CAP')
  await Quote.updateOne({ quoteId: b.quoteId }, { $set: { maxChargeVox: 7, expiresAt: new Date(0) } })
  assert.equal((await post('quick-suggestions', b)).json().code, 'QUICK_QUOTE_UNAVAILABLE')
  const c = await quoted('no-funds'); await Device.updateOne({ fingerprint: fp }, { $set: { balance: 6 } })
  assert.equal((await post('quick-suggestions', c)).json().code, 'QUICK_RESERVATION_REJECTED')
  assert.equal(calls, 0)
})
test('zero priced completion still reserves durable evidence; output order closed and bounded', async () => {
  await config.set(service.PRICE, 0)
  behavior = () => ({ content: JSON.stringify({ suggestions: [{ id: 'order', kind: 'order', reason: contract.REASON,
    evidence_refs: ['media:one', 'media:two'], patch: { before: ['one', 'two'], after: ['two', 'one'] } }] }) })
  const b = await quoted(); const result = (await post('quick-suggestions', b)).json()
  assert.equal(result.status, 'completed'); assert.equal(result.creditCharged, 0)
  assert.equal(await balance(), 100); assert.equal((await marker()).amount, 0)
  assert.throws(() => contract.output('{"suggestions":[],"crop":true}', r, 0))
})
test('real gateway uses only first configured provider, one HTTP attempt on success/error, no redirects or fallback', async () => {
  const Provider = require('../src/models/AiProvider')
  const { encrypt } = require('../src/utils/crypto')
  const axios = require('axios'), original = axios.post, mockedPrepare = gateway.prepareQuick
  await Provider.create([
    { name: 'first', role: 'assist', type: 'openai_compat', model: 'fixture', baseUrl: 'https://first.invalid/v1', apiKeyEnc: encrypt('fixture-only'), priority: 1 },
    { name: 'second', role: 'assist', type: 'openai_compat', model: 'fixture', baseUrl: 'https://second.invalid/v1', apiKeyEnc: encrypt('fixture-only'), priority: 2 },
  ])
  gateway.invalidateProviders(); gateway.prepareQuick = prepare
  let requests = 0, fail = false
  axios.post = async (url, payload, opts) => {
    requests++; assert.equal(url, 'https://first.invalid/v1/chat/completions')
    assert.equal(opts.maxRedirects, 0); assert.equal(opts.maxContentLength, 32768)
    assert.equal(payload.messages.length, 2)
    assert.equal(typeof payload.messages[1].content, 'string')
    if (fail) throw Error('network timeout')
    return { status: 200, data: { choices: [{ message: { content: '{"suggestions":[]}' }, finish_reason: 'stop' }] } }
  }
  try {
    const a = await quoted('gateway-success')
    assert.equal((await post('quick-suggestions', a)).json().status, 'completed')
    fail = true
    const b = await quoted('gateway-fail')
    assert.equal((await post('quick-suggestions', b)).json().status, 'usage_unknown')
    assert.equal(requests, 2)
    assert.equal((await post('quick-suggestions', b)).json().status, 'usage_unknown')
    assert.equal(requests, 2)
  } finally { axios.post = original; gateway.prepareQuick = mockedPrepare; gateway.invalidateProviders() }
})
test('privacy bounds and crop quote refusal; fresh valid commitments cannot bypass closed metadata', async () => {
  assert.equal((await post('quick-suggestion-quotes', { ...binding(), kinds: ['crop'] })).statusCode, 400)
  const mutations = [
    () => { r.scope.text.headline = 'x'.repeat(81) },
    () => { r.scope.text.cta = '\u0000secret' },
    () => { r.scope.media[0].path = '/private/file.png' },
    () => { r.scope.media[0].kind = 'audio' },
    () => { r.scope.media.push(...Array(8).fill(r.scope.media[0])) },
  ]
  const original = structuredClone(r)
  for (const mutate of mutations) {
    r = structuredClone(original); mutate(); commit()
    const b = await quoted('privacy-' + mutations.indexOf(mutate))
    assert.ok((await post('quick-suggestions', b)).statusCode >= 400)
  }
  assert.equal(calls, 0); assert.equal(await balance(), 100)
})
test('failed result wallet write after provider becomes unknown and never dispatches again', async () => {
  const b = await quoted(); const original = reservations.recordResult
  reservations.recordResult = async () => { throw Error('durable result write unavailable') }
  try { assert.equal((await post('quick-suggestions', b)).json().status, 'usage_unknown') }
  finally { reservations.recordResult = original }
  assert.equal((await marker()).state, 'usage_unknown'); assert.equal(calls, 1)
  assert.equal((await post('quick-suggestions', b)).json().status, 'usage_unknown')
  assert.equal(calls, 1); assert.equal(await balance(), 93)
})
