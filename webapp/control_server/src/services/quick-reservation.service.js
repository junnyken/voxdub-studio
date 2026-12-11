'use strict'
// Standalone Mongo: ONLY the wallet marker is authoritative. Projection/ledger
// failures propagate, never compensate blindly, never return dispatch permission.
const { createHash } = require('node:crypto')
const Device = require('../models/Device')
const Quote = require('../models/QuickSuggestionQuote')
const Reservation = require('../models/QuickReservation')
const Ledger = require('../models/CreditLedger')
const config = require('./config.service')
const quotes = require('./quick-suggestion.service')
const MAX_OPS = 128 // Permanent bounded tombstones; exhaustion fails closed. No pruning.
const MAX_RESULT_BYTES = 16384
const writeConcern = { w: 1, j: true }
const fail = code => { throw Object.assign(new Error(code), { code }) }
function closed(x, keys) {
  if (!x || Array.isArray(x) || typeof x !== 'object' || Object.keys(x).length !== keys.length || keys.some(k => !Object.hasOwn(x, k))) fail('QUICK_INVALID_REQUEST')
}
function identity(fingerprint, jobId) {
  if (!/^[a-f0-9]{64}$/.test(fingerprint) || typeof fingerprint !== 'string'
      || typeof jobId !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(jobId)) fail('QUICK_INVALID_IDENTITY')
  return createHash('sha256').update(`${fingerprint}:${jobId}`).digest('hex')
}
function request(fingerprint, body) {
  closed(body, ['task', 'user_id', 'input_sha256', 'scope_sha256', 'kinds', 'quoteId', 'consent'])
  closed(body.consent, ['consentId', 'quote_sha256', 'jobId', 'accepted'])
  const c = body.consent
  const opId = identity(fingerprint, c.jobId)
  if (body.user_id !== fingerprint || body.task !== 'quick_template_suggestions' || c.accepted !== true) fail('QUICK_BINDING_MISMATCH')
  for (const x of [body.input_sha256, body.scope_sha256, c.quote_sha256]) if (typeof x !== 'string' || !/^[a-f0-9]{64}$/.test(x)) fail('QUICK_INVALID_REQUEST')
  for (const x of [body.quoteId, c.consentId]) if (typeof x !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(x)) fail('QUICK_INVALID_REQUEST')
  if (!Array.isArray(body.kinds) || !body.kinds.length || body.kinds.length > 3 || new Set(body.kinds).size !== body.kinds.length || body.kinds.some(k => !['text', 'order', 'crop'].includes(k))) fail('QUICK_INVALID_REQUEST')
  const binding = JSON.stringify([body.task, fingerprint, body.input_sha256, body.scope_sha256, [...body.kinds].sort(), body.quoteId, c.consentId, c.quote_sha256, c.jobId])
  return { opId, binding, jobId: c.jobId, quoteId: body.quoteId }
}
async function wallet(fingerprint) {
  const d = await Device.findOne({ fingerprint }).select('+quickWalletOps').lean()
  if (!d) fail('QUICK_DEVICE_NOT_FOUND')
  return d
}
function find(d, opId) { return (d.quickWalletOps || []).find(m => m.opId === opId) }
async function ledger(d, m, refund = false) {
  const idempotencyKey = `quick:${m.opId}:${refund ? 'refund' : 'debit'}`
  const doc = { fingerprint: d.fingerprint, deviceId: d._id,
    delta: refund ? m.amount : -m.amount,
    balanceAfter: refund ? m.refundBalanceAfter : m.debitBalanceAfter,
    type: refund ? 'refund' : 'hold', idempotencyKey,
    description: 'Quick exact quote reservation', metadata: { opId: m.opId, quoteId: m.quoteId } }
  try { await Ledger.updateOne({ idempotencyKey }, { $setOnInsert: doc }, { upsert: true, writeConcern }) }
  catch (e) { if (e.code !== 11000) throw e }
}
async function project(d, m) {
  await ledger(d, m)
  if (m.state === 'released') await ledger(d, m, true)
  // A stale reconciler cannot overwrite a newer projection.
  try {
    await Reservation.updateOne({ opId: m.opId, revision: { $lte: m.revision } }, { $set: {
      fingerprint: d.fingerprint, jobId: m.jobId, quoteId: m.quoteId,
      revision: m.revision, state: m.state, evidence: m,
    }, $setOnInsert: { opId: m.opId } }, { upsert: true, writeConcern })
  } catch (e) { if (e.code !== 11000) throw e }
  return m
}
async function ready() {
  for (const [model, keys] of [[Device, ['fingerprint']], [Ledger, ['idempotencyKey']],
    [Reservation, ['opId']], [Reservation, ['fingerprint', 'jobId']], [Reservation, ['fingerprint', 'quoteId']]]) {
    const indexes = await model.collection.indexes()
    if (!indexes.some(i => i.unique && !i.partialFilterExpression && !i.sparse
      && JSON.stringify(Object.keys(i.key)) === JSON.stringify(keys))) fail('QUICK_INDEXES_REQUIRED')
  }
}
async function reserve(fingerprint, body) {
  await ready()
  const r = request(fingerprint, body)
  let d = await wallet(fingerprint), m = find(d, r.opId)
  if (m) {
    if (m.binding !== r.binding) fail('QUICK_JOB_CONFLICT')
    return project(d, m)
  }
  if (await config.get(quotes.ENABLED) !== true || await config.get('credit.enabled') !== true || await config.get('maintenance.mode')) fail('QUICK_UNAVAILABLE')
  const q = await Quote.findOne({ quoteId: r.quoteId, fingerprint }).lean()
  if (!q || q.state !== 'issued' || q.expiresAt <= new Date()) fail('QUICK_QUOTE_UNAVAILABLE')
  const amount = q.priceVox
  if (!Number.isSafeInteger(amount) || amount < 0 || !Number.isSafeInteger(q.maxChargeVox) || q.maxChargeVox !== amount || await config.get(quotes.PRICE) !== amount) fail('QUICK_INVALID_CAP')
  if (quotes.quoteHash(q) !== body.consent.quote_sha256 || q.task !== body.task || q.input_sha256 !== body.input_sha256 || q.scope_sha256 !== body.scope_sha256 || JSON.stringify([...q.kinds].sort()) !== JSON.stringify([...body.kinds].sort())) fail('QUICK_BINDING_MISMATCH')
  const marker = { ...r, amount, state: 'reserved', revision: 0, expiresAt: q.expiresAt, createdAt: new Date() }
  // $literal prevents caller strings being interpreted as aggregation expressions.
  d = await Device.findOneAndUpdate({ fingerprint, status: 'active',
    balance: { $gte: amount, $lte: Number.MAX_SAFE_INTEGER },
    quickWalletOps: { $not: { $elemMatch: { $or: [{ opId: r.opId }, { quoteId: r.quoteId }] } } },
    $expr: { $and: [{ $lt: [{ $size: { $ifNull: ['$quickWalletOps', []] } }, MAX_OPS] }, { $eq: ['$balance', { $floor: '$balance' }] }] },
  }, [{ $set: { balance: { $subtract: ['$balance', amount] }, quickWalletOps: { $concatArrays: [
    { $ifNull: ['$quickWalletOps', []] }, [{ $mergeObjects: [{ $literal: marker }, { debitBalanceAfter: { $subtract: ['$balance', amount] } }] }],
  ] } } }], { new: true, writeConcern }).select('+quickWalletOps').lean()
  if (!d) {
    d = await wallet(fingerprint); m = find(d, r.opId)
    if (!m || m.binding !== r.binding) fail('QUICK_RESERVATION_REJECTED')
  } else m = find(d, r.opId)
  return project(d, m)
}
// Internal trusted integration only. These methods MUST NOT accept raw HTTP bodies.
async function transition(fingerprint, jobId, from, state, extra = {}, refund = false) {
  await ready()
  const opId = identity(fingerprint, jobId)
  const d = await Device.findOneAndUpdate({ fingerprint,
    ...(state === 'dispatch_claimed' ? { status: 'active' } : {}),
    ...(refund ? { balance: { $gte: 0, $lte: Number.MAX_SAFE_INTEGER } } : {}),
    quickWalletOps: { $elemMatch: { opId, state: { $in: from }, ...(state === 'dispatch_claimed' ? { expiresAt: { $gt: new Date() } } : {}) } },
    ...(refund ? { $expr: { $lte: [{ $add: ['$balance', { $let: { vars: { m: { $arrayElemAt: [{ $filter: { input: '$quickWalletOps', as: 'm', cond: { $eq: ['$$m.opId', opId] } } }, 0] } }, in: '$$m.amount' } }] }, Number.MAX_SAFE_INTEGER] } } : {}),
  }, [{ $set: {
    ...(refund ? { balance: { $add: ['$balance', { $let: { vars: { m: { $arrayElemAt: [{ $filter: { input: '$quickWalletOps', as: 'm', cond: { $eq: ['$$m.opId', opId] } } }, 0] } }, in: '$$m.amount' } }] } } : {}),
    quickWalletOps: { $map: { input: '$quickWalletOps', as: 'm', in: { $cond: [{ $eq: ['$$m.opId', opId] }, { $mergeObjects: ['$$m', { $literal: { ...extra, state } }, { revision: { $add: ['$$m.revision', 1] }, ...(refund ? { refundBalanceAfter: { $add: ['$balance', '$$m.amount'] } } : {}) }] }, '$$m'] } } },
  } }], { new: true, writeConcern }).select('+quickWalletOps').lean()
  const current = d || await wallet(fingerprint), m = find(current, opId)
  if (!m) fail('QUICK_RESERVATION_NOT_FOUND')
  await project(current, m)
  return { reservation: m, changed: Boolean(d) }
}
async function claimDispatch(fingerprint, jobId) {
  if (await config.get(quotes.ENABLED) !== true || await config.get('credit.enabled') !== true || await config.get('maintenance.mode')) fail('QUICK_UNAVAILABLE')
  // Expired reservations are never dispatched. Concurrent release/claim is wallet CAS.
  const d = await wallet(fingerprint), m = find(d, identity(fingerprint, jobId))
  if (!m || m.expiresAt <= new Date()) fail('QUICK_QUOTE_EXPIRED')
  return transition(fingerprint, jobId, ['reserved'], 'dispatch_claimed')
}
async function recordResult(fingerprint, jobId, result) {
  if (!result || typeof result !== 'object' || Array.isArray(result)) fail('QUICK_INVALID_RESULT')
  const encoded = JSON.stringify(result)
  if (Buffer.byteLength(encoded) > MAX_RESULT_BYTES) fail('QUICK_RESULT_TOO_LARGE')
  return transition(fingerprint, jobId, ['dispatch_claimed', 'usage_unknown'], 'result', { result: JSON.parse(encoded) })
}
const markUsageUnknown = (fp, job) => transition(fp, job, ['dispatch_claimed'], 'usage_unknown')
// Refund ONLY before any dispatch claim. Unknown usage requires future audited resolution.
const release = (fp, job) => transition(fp, job, ['reserved'], 'released', {}, true)
async function reconcile(fingerprint) {
  await ready()
  const d = await wallet(fingerprint)
  for (const m of d.quickWalletOps || []) await project(d, m)
  return { checked: (d.quickWalletOps || []).length }
}
module.exports = { reserve, claimDispatch, recordResult, markUsageUnknown, release, reconcile, MAX_OPS, MAX_RESULT_BYTES }
