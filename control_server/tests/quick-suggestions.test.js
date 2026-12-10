'use strict'
const { setTestEnv, startDb, stopDb, clearDb } = require('./helpers/db')
setTestEnv()
const { test, before, after, beforeEach } = require('node:test')
const assert = require('node:assert/strict')
const Fastify = require('fastify')
const Device = require('../src/models/Device')
const Quote = require('../src/models/QuickSuggestionQuote')
const config = require('../src/services/config.service')
const service = require('../src/services/quick-suggestion.service')
const { signToken } = require('../src/services/device.service')
let app, headers, body
before(async () => {
  await startDb()
  await Quote.init()
  app = Fastify({ logger: false })
  await app.register(require('../src/routes/quick-suggestions'), { prefix: '/v1/ai' })
  await app.ready()
})
after(async () => { await app.close(); await stopDb() })
beforeEach(async () => {
  await clearDb(); config.invalidate()
  const d = await Device.create({ fingerprint: 'a'.repeat(64) })
  headers = { authorization: `Bearer ${signToken(d)}` }
  body = { task: 'quick_template_suggestions', user_id: d.fingerprint,
    input_sha256: 'b'.repeat(64), scope_sha256: 'c'.repeat(64), kinds: ['text', 'crop'] }
})
const post = (path, payload, h = headers) => app.inject({ method: 'POST', url: `/v1/ai/${path}`, headers: h, payload })
async function enabled(price = 7) {
  await config.set(service.ENABLED, true); await config.set(service.PRICE, price)
}
async function quoted() {
  const res = await post('quick-suggestion-quotes', body)
  assert.equal(res.statusCode, 200, res.body)
  const q = res.json()
  const stored = await Quote.findOne({ quoteId: q.quoteId }).lean()
  return { ...body, quoteId: q.quoteId, consent: { consentId: 'consent-1', jobId: 'job-1', accepted: true, quote_sha256: service.quoteHash(stored) } }
}
test('authentication, default off, unknown price never creates quote', async () => {
  assert.equal((await post('quick-suggestion-quotes', body, {})).statusCode, 401)
  assert.equal((await post('quick-suggestion-quotes', body)).json().code, 'QUICK_UNAVAILABLE')
  await config.set(service.ENABLED, true)
  for (const price of [undefined, null, '7', -1, 0.5, Number.MAX_SAFE_INTEGER + 1]) {
    if (price !== undefined) await config.set(service.PRICE, price)
    assert.equal((await post('quick-suggestion-quotes', body)).json().code, 'QUICK_PRICE_UNAVAILABLE')
  }
  assert.equal(await Quote.countDocuments(), 0)
})
test('closed schema, distinct opt-in, authenticated identity', async () => {
  await enabled()
  for (const invalid of [{ ...body, extra: true }, { ...body, kinds: [] }, { ...body, kinds: ['text', 'text'] }, { ...body, kinds: ['image'] }, { ...body, input_sha256: 'x' }]) {
    assert.equal((await post('quick-suggestion-quotes', invalid)).statusCode, 400)
  }
  assert.equal((await post('quick-suggestion-quotes', { ...body, user_id: 'other' })).statusCode, 409)
})
test('exact integer cap, real config update, zero price, TTL index', async () => {
  await enabled(0)
  for (const price of [0, 19, Number.MAX_SAFE_INTEGER]) {
    await config.set(service.PRICE, price)
    const q = (await post('quick-suggestion-quotes', body)).json()
    assert.equal(q.priceVox, price); assert.equal(q.maxChargeVox, price)
    assert.ok(q.expiresAt > Date.now() / 1000)
    assert.deepEqual(q.kinds, ['crop', 'text'])
  }
  const indexes = await Quote.collection.indexes()
  assert.ok(indexes.some(i => i.key.purgeAt === 1 && i.expireAfterSeconds === 0))
})
test('all binding/consent mutations rejected before consumption', async () => {
  await enabled(); const use = await quoted()
  const other = await Device.create({ fingerprint: 'd'.repeat(64) })
  const wrong = { authorization: `Bearer ${signToken(other)}` }
  assert.equal((await post('quick-suggestions', { ...use, user_id: other.fingerprint }, wrong)).statusCode, 404)
  for (const changed of [
    { ...use, input_sha256: 'e'.repeat(64) }, { ...use, scope_sha256: 'e'.repeat(64) },
    { ...use, kinds: ['order'] }, { ...use, task: 'other' }, { ...use, extra: true },
    { ...use, consent: { ...use.consent, accepted: false } },
    { ...use, consent: { ...use.consent, quote_sha256: 'e'.repeat(64) } },
    { ...use, consent: { ...use.consent, extra: true } },
  ]) assert.ok((await post('quick-suggestions', changed)).statusCode >= 400)
  assert.equal((await Quote.findOne({ quoteId: use.quoteId })).state, 'issued')
})
test('expiry checked in application while document still exists; price change invalidates', async () => {
  await enabled(); const use = await quoted()
  await config.set(service.PRICE, 8)
  assert.equal((await post('quick-suggestions', use)).json().code, 'QUICK_PRICE_CHANGED')
  await Quote.updateOne({ quoteId: use.quoteId }, { $set: { expiresAt: new Date(Date.now() - 1000) } })
  assert.equal((await post('quick-suggestions', use)).json().code, 'QUICK_QUOTE_EXPIRED')
  assert.equal(await Quote.countDocuments(), 1)
})
test('same consent replay/concurrency records one unavailable receipt with no charge', async () => {
  await enabled(); const use = await quoted()
  const results = await Promise.all(Array.from({ length: 12 }, () => post('quick-suggestions', use)))
  for (const r of results) {
    assert.equal(r.statusCode, 503)
    assert.deepEqual(r.json(), { status: 'unavailable', code: 'QUICK_EXECUTION_UNAVAILABLE', usage_status: 'not_sent', creditCharged: 0 })
  }
  assert.equal(await Quote.countDocuments({ state: 'consumed' }), 1)
  assert.equal((await post('quick-suggestions', { ...use, consent: { ...use.consent, jobId: 'another' } })).json().code, 'QUICK_QUOTE_USED')
  assert.equal((await post('quick-suggestions', { ...use, consent: { ...use.consent, consentId: 'another' } })).json().code, 'QUICK_QUOTE_USED')
  assert.equal((await Device.findOne({ fingerprint: body.user_id })).balance, 0)
})
test('concurrent distinct jobs cannot consume same quote; one job cannot consume distinct quotes', async () => {
  await enabled(); const use = await quoted()
  const results = await Promise.all(['one', 'two'].map(jobId => post('quick-suggestions', { ...use, consent: { ...use.consent, jobId } })))
  assert.deepEqual(results.map(r => r.statusCode).sort(), [409, 503])
  const use2 = await quoted()
  const winner = await Quote.findOne({ quoteId: use.quoteId }).lean()
  use2.consent.jobId = winner.jobId
  assert.equal((await post('quick-suggestions', use2)).json().code, 'QUICK_JOB_CONFLICT')
})
test('actual app registers both routes with authentication', async () => {
  const real = await require('../src/app').build({ mongo: false, logger: false })
  try {
    for (const path of ['quick-suggestion-quotes', 'quick-suggestions']) {
      const res = await real.inject({ method: 'POST', url: `/v1/ai/${path}`, payload: body })
      assert.equal(res.statusCode, 401, res.body)
    }
  } finally { await real.close() }
})
test('canonical public quote digest binds exact cap', async () => {
  await enabled(); const use = await quoted()
  const q = (await post('quick-suggestion-quotes', body)).json()
  const { createHash } = require('node:crypto')
  const doc = await Quote.findOne({ quoteId: q.quoteId }).lean()
  const hash = value => createHash('sha256').update(JSON.stringify(value, Object.keys(value).sort())).digest('hex')
  assert.equal(service.quoteHash(doc), hash(q))
  use.quoteId = q.quoteId
  use.consent.quote_sha256 = hash({ ...q, maxChargeVox: q.maxChargeVox + 1 })
  assert.equal((await post('quick-suggestions', use)).json().code, 'QUICK_BINDING_MISMATCH')
  assert.equal((await Quote.findOne({ quoteId: q.quoteId })).state, 'issued')
})
