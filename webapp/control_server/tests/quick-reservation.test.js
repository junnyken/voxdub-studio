'use strict'
const { setTestEnv, startDb, stopDb, clearDb } = require('./helpers/db')
setTestEnv()
const { test, before, after, beforeEach } = require('node:test')
const assert = require('node:assert/strict')
const Device = require('../src/models/Device')
const Quote = require('../src/models/QuickSuggestionQuote')
const Reservation = require('../src/models/QuickReservation')
const Ledger = require('../src/models/CreditLedger')
const config = require('../src/services/config.service')
const quotes = require('../src/services/quick-suggestion.service')
let service = require('../src/services/quick-reservation.service')
const fp = 'a'.repeat(64)
let seq = 0
before(async () => { await startDb(); await Promise.all([Device.init(), Quote.init(), Reservation.init(), Ledger.init()]) })
after(stopDb)
beforeEach(async () => {
  await clearDb(); config.invalidate(); seq = 0
  await config.set('credit.enabled', true); await config.set(quotes.ENABLED, true); await config.set(quotes.PRICE, 7)
  await Device.create({ fingerprint: fp, balance: 100, trialGranted: true })
})
async function body(jobId = `job-${++seq}`) {
  const b = { task: 'quick_template_suggestions', user_id: fp, input_sha256: 'b'.repeat(64), scope_sha256: 'c'.repeat(64), kinds: ['text'] }
  const q = await quotes.issue(fp, b)
  const doc = await Quote.findOne({ quoteId: q.quoteId }).lean()
  return { ...b, quoteId: q.quoteId, consent: { jobId, consentId: `consent-${jobId}`, accepted: true, quote_sha256: quotes.quoteHash(doc) } }
}
async function balance() { return (await Device.findOne({ fingerprint: fp })).balance }
function restart() { delete require.cache[require.resolve('../src/services/quick-reservation.service')]; service = require('../src/services/quick-reservation.service') }
async function fault(model, method, work) {
  const original = model[method]
  model[method] = async () => { throw new Error('injected persistence outage') }
  try { await work() } finally { model[method] = original }
}
test('standalone Mongo failure after debit before reservation persistence recovers once-only after restart/quote deletion', async () => {
  const b = await body()
  await fault(Reservation, 'updateOne', async () => assert.rejects(service.reserve(fp, b), /injected/))
  assert.equal(await balance(), 93); assert.equal(await Reservation.countDocuments(), 0)
  await Quote.deleteMany({}); restart()
  // A fresh Node process uses only persisted Mongo evidence, no module memory.
  const { spawnSync } = require('node:child_process')
  const mongoose = require('mongoose')
  const child = spawnSync(process.execPath, ['-e', `
    const mongoose = require('mongoose');
    const s = require('./src/services/quick-reservation.service');
    const b = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    (async () => {
      await mongoose.connect(process.env.QUICK_TEST_URI, { dbName: process.env.QUICK_TEST_DB });
      await s.reconcile(b.user_id);
      const m = await s.reserve(b.user_id, b);
      require('node:assert/strict').equal(m.state, 'reserved');
      await mongoose.disconnect();
    })().catch(e => { console.error(e); process.exit(1) });
  `], { cwd: require('node:path').join(__dirname, '..'), input: JSON.stringify(b), encoding: 'utf8', timeout: 30000,
    env: { ...process.env, QUICK_TEST_URI: process.env.TEST_MONGO_URI, QUICK_TEST_DB: mongoose.connection.name } })
  assert.equal(child.status, 0, child.stderr)
  await service.reconcile(fp)
  assert.equal((await service.reserve(fp, b)).state, 'reserved')
  assert.equal(await balance(), 93); assert.equal(await Ledger.countDocuments(), 1)
  assert.equal(await Reservation.countDocuments(), 1)
})
test('failure before ledger persistence retains wallet evidence; repeated reconcile repairs exactly one entry', async () => {
  const b = await body()
  await fault(Ledger, 'updateOne', async () => assert.rejects(service.reserve(fp, b), /injected/))
  assert.equal(await balance(), 93); assert.equal(await Ledger.countDocuments(), 0)
  restart(); await Promise.all(Array.from({ length: 12 }, () => service.reconcile(fp)))
  assert.equal(await Ledger.countDocuments(), 1); assert.equal(await balance(), 93)
})
test('same-job concurrency/retries debit once; exact cap and one dispatch claim', async () => {
  const b = await body()
  await Promise.all(Array.from({ length: 20 }, () => service.reserve(fp, b)))
  assert.equal(await balance(), 93); assert.equal(await Ledger.countDocuments(), 1)
  const claims = await Promise.all(Array.from({ length: 20 }, () => service.claimDispatch(fp, b.consent.jobId)))
  assert.equal(claims.filter(c => c.changed).length, 1)
  restart(); await service.reconcile(fp)
  assert.equal((await service.claimDispatch(fp, b.consent.jobId)).changed, false)
  await service.markUsageUnknown(fp, b.consent.jobId)
  assert.equal((await service.release(fp, b.consent.jobId)).changed, false)
  assert.equal((await service.claimDispatch(fp, b.consent.jobId)).changed, false)
  assert.equal(await balance(), 93)
  const result = { suggestions: [], usage_status: 'known' }
  assert.equal((await service.recordResult(fp, b.consent.jobId, result)).reservation.state, 'result')
  assert.equal((await service.recordResult(fp, b.consent.jobId, { replaced: true })).changed, false)
  assert.equal(await balance(), 93)
})
test('dispatch projection interruption never returns permission or permits redispatch', async () => {
  const b = await body(); await service.reserve(fp, b)
  await fault(Reservation, 'updateOne', async () => assert.rejects(service.claimDispatch(fp, b.consent.jobId), /injected/))
  restart(); await service.reconcile(fp)
  assert.equal((await service.claimDispatch(fp, b.consent.jobId)).changed, false)
  await service.markUsageUnknown(fp, b.consent.jobId)
  assert.equal((await service.release(fp, b.consent.jobId)).changed, false)
})
test('refund interruption at ledger and projection writes repairs without second credit', async () => {
  for (const model of [Ledger, Reservation]) {
    const b = await body(); await service.reserve(fp, b)
    await fault(model, 'updateOne', async () => assert.rejects(service.release(fp, b.consent.jobId), /injected/))
    assert.equal(await balance(), 100)
    restart(); await service.reconcile(fp)
    await Promise.all(Array.from({ length: 10 }, () => service.release(fp, b.consent.jobId)))
    assert.equal(await balance(), 100)
    assert.equal((await service.reserve(fp, b)).state, 'released')
  }
  assert.equal(await Ledger.countDocuments({ type: 'refund' }), 2)
})
test('release versus dispatch atomic race never refunds a dispatch claim', async () => {
  for (let i = 0; i < 10; i++) {
    const b = await body(); await service.reserve(fp, b)
    const [release, claim] = await Promise.all([service.release(fp, b.consent.jobId), service.claimDispatch(fp, b.consent.jobId)])
    assert.equal(Number(release.changed) + Number(claim.changed), 1)
    const d = await Device.findOne({ fingerprint: fp }).select('+quickWalletOps').lean()
    const m = d.quickWalletOps.find(m => m.jobId === b.consent.jobId)
    assert.ok(['released', 'dispatch_claimed'].includes(m.state))
    assert.equal(await Ledger.countDocuments({ idempotencyKey: `quick:${m.opId}:refund` }), m.state === 'released' ? 1 : 0)
  }
})
test('same quote different jobs and same job different quotes have one winner', async () => {
  const b = await body('same'), c = await body('same')
  const r = await Promise.allSettled([service.reserve(fp, b), service.reserve(fp, c)])
  assert.equal(r.filter(x => x.status === 'fulfilled').length, 1)
  assert.equal(await balance(), 93)
  const d = await body('other')
  const e = { ...d, consent: { ...d.consent, jobId: 'different' } }
  const s = await Promise.allSettled([service.reserve(fp, d), service.reserve(fp, e)])
  assert.equal(s.filter(x => x.status === 'fulfilled').length, 1)
  assert.equal(await balance(), 86)
})
test('concurrent insufficient funds has no debit fallback and balance never negative', async () => {
  await Device.updateOne({ fingerprint: fp }, { $set: { balance: 7 } })
  const inputs = await Promise.all(Array.from({ length: 12 }, () => body()))
  const results = await Promise.allSettled(inputs.map(b => service.reserve(fp, b)))
  assert.equal(results.filter(r => r.status === 'fulfilled').length, 1)
  assert.equal(await balance(), 0); assert.equal(await Ledger.countDocuments(), 1)
})
test('all input/consent/device bindings and caller marker forgery rejected before any debit', async () => {
  const b = await body()
  for (const bad of [
    { ...b, quickWalletOps: [{ amount: 0 }] }, { ...b, priceVox: 0 }, { ...b, maxChargeVox: 0 },
    { ...b, user_id: 'd'.repeat(64) }, { ...b, input_sha256: 'd'.repeat(64) },
    { ...b, scope_sha256: 'd'.repeat(64) }, { ...b, kinds: ['crop'] }, { ...b, task: 'other' },
    ...['accepted', 'quote_sha256', 'consentId'].map(k => ({ ...b, consent: { ...b.consent, [k]: k === 'accepted' ? false : '' } })),
  ]) await assert.rejects(service.reserve(fp, bad))
  assert.equal(await balance(), 100); assert.equal(await Ledger.countDocuments(), 0)
  await service.reserve(fp, b)
  await assert.rejects(service.reserve(fp, { ...b, consent: { ...b.consent, consentId: 'different' } }), /QUICK_JOB_CONFLICT/)
})
test('cap safe exact integer, zero accepted, invalid persisted caps fail closed', async () => {
  for (const cap of [-1, 0.5, Number.MAX_SAFE_INTEGER + 1, '7', 8]) {
    const b = await body()
    await Quote.collection.updateOne({ quoteId: b.quoteId }, { $set: { maxChargeVox: cap } })
    await assert.rejects(service.reserve(fp, b), /QUICK_INVALID_CAP/)
  }
  await config.set(quotes.PRICE, 0)
  const b = await body(); assert.equal((await service.reserve(fp, b)).amount, 0)
  assert.equal(await balance(), 100)
  await service.release(fp, b.consent.jobId); assert.equal(await balance(), 100)
})
test('per-wallet lifetime bound fails closed and never discards financial evidence', async () => {
  await config.set(quotes.PRICE, 0)
  for (let i = 0; i < service.MAX_OPS; i++) { const b = await body(); await service.reserve(fp, b); await service.release(fp, b.consent.jobId) }
  await assert.rejects(service.reserve(fp, await body()), /QUICK_RESERVATION_REJECTED/)
  const d = await Device.findOne({ fingerprint: fp }).select('+quickWalletOps').lean()
  assert.equal(d.quickWalletOps.length, service.MAX_OPS)
  assert.equal(await Reservation.countDocuments(), service.MAX_OPS)
})
test('off/blocked/expired fail closed, result bounded, financial model has no TTL', async () => {
  const b = await body(); await config.set(quotes.ENABLED, false)
  await assert.rejects(service.reserve(fp, b), /QUICK_UNAVAILABLE/)
  await config.set(quotes.ENABLED, true); await service.reserve(fp, b)
  await assert.rejects(service.recordResult(fp, b.consent.jobId, { text: 'a'.repeat(service.MAX_RESULT_BYTES) }), /QUICK_RESULT_TOO_LARGE/)
  await Device.updateOne({ fingerprint: fp }, { $set: { status: 'blocked' } })
  assert.equal((await service.claimDispatch(fp, b.consent.jobId)).changed, false)
  await Device.updateOne({ fingerprint: fp }, { $set: { status: 'active', 'quickWalletOps.0.expiresAt': new Date(0) } })
  await assert.rejects(service.claimDispatch(fp, b.consent.jobId), /QUICK_QUOTE_EXPIRED/)
  await service.release(fp, b.consent.jobId)
  assert.equal(await balance(), 100)
  assert.equal((await Reservation.collection.indexes()).some(i => i.expireAfterSeconds !== undefined), false)
})
test('real HTTP register/quick endpoints cannot forge, overwrite or expose wallet markers', async () => {
  const app = require('fastify')({ logger: false })
  await app.register(require('../src/routes/device'), { prefix: '/v1/device' })
  await app.register(require('../src/routes/quick-suggestions'), { prefix: '/v1/ai' })
  await app.ready()
  try {
    const b = await body(); await service.reserve(fp, b)
    const r = await app.inject({ method: 'POST', url: '/v1/device/register', payload: { fingerprint: fp, balance: 99999, quickWalletOps: [] } })
    assert.equal(r.statusCode, 200, r.body)
    assert.equal(r.body.includes('quickWalletOps'), false); assert.equal(await balance(), 93)
    const headers = { authorization: `Bearer ${r.json().token}` }
    const q = await app.inject({ method: 'POST', url: '/v1/ai/quick-suggestions', headers, payload: { ...b, quickWalletOps: [] } })
    assert.equal(q.statusCode, 400)
    const d = await Device.findOne({ fingerprint: fp }).select('+quickWalletOps').lean()
    assert.equal(d.quickWalletOps.length, 1)
    assert.equal((await Device.findOne({ fingerprint: fp }).lean()).quickWalletOps, undefined)
  } finally { await app.close() }
})
test('missing financial unique index refuses debit before any mutation', async () => {
  const b = await body()
  await Ledger.collection.dropIndex('idempotencyKey_1')
  try {
    await assert.rejects(service.reserve(fp, b), /QUICK_INDEXES_REQUIRED/)
    assert.equal(await balance(), 100)
  } finally { await Ledger.createIndexes() }
})

test('result write interruption preserves real result durably and never replaces it on retry', async () => {
  const b = await body(); await service.reserve(fp, b); await service.claimDispatch(fp, b.consent.jobId)
  const result = { receipt: 'server-validated-output-fixture' }
  await fault(Reservation, 'updateOne', async () => assert.rejects(service.recordResult(fp, b.consent.jobId, result), /injected/))
  restart(); await service.reconcile(fp)
  const m = await service.reserve(fp, b)
  assert.equal(m.state, 'result'); assert.deepEqual(m.result, result)
  assert.equal((await service.recordResult(fp, b.consent.jobId, { changed: true })).changed, false)
  assert.equal((await service.claimDispatch(fp, b.consent.jobId)).changed, false)
  assert.equal((await service.release(fp, b.consent.jobId)).changed, false)
  assert.equal(await balance(), 93)
})
