'use strict'
const { randomUUID, createHash } = require('node:crypto')
const Quote = require('../models/QuickSuggestionQuote')
const config = require('./config.service')
const TASK = 'quick_template_suggestions'
// Existing admin PUT /v1/admin/config/:key supports these keys; absent => off/unknown.
const ENABLED = 'ai.quick_suggestions.enabled'
const PRICE = 'credit.cost.assist.quick_template_suggestions'
const fields = ['task', 'user_id', 'input_sha256', 'scope_sha256', 'kinds']
function fail(code, statusCode = 400) {
  throw Object.assign(new Error(code), { code, statusCode })
}
function closed(value, keys) {
  if (!value || typeof value !== 'object' || Array.isArray(value)
      || Object.keys(value).length !== keys.length || keys.some(k => !Object.hasOwn(value, k))) fail('QUICK_INVALID_REQUEST')
}
function binding(body, fingerprint) {
  if (body.task !== TASK || body.user_id !== fingerprint) fail('QUICK_BINDING_MISMATCH', 409)
  for (const key of ['input_sha256', 'scope_sha256']) {
    if (typeof body[key] !== 'string' || !/^[a-f0-9]{64}$/.test(body[key])) fail('QUICK_INVALID_REQUEST')
  }
  if (!Array.isArray(body.kinds) || !body.kinds.length || body.kinds.length > 2
      || body.kinds.some(k => !['text', 'order'].includes(k))
      || new Set(body.kinds).size !== body.kinds.length) fail('QUICK_INVALID_REQUEST')
}
function publicQuote(q) {
  return { quoteId: q.quoteId, task: q.task, user_id: q.fingerprint,
    input_sha256: q.input_sha256, scope_sha256: q.scope_sha256,
    kinds: [...q.kinds].sort(), priceVox: q.priceVox, maxChargeVox: q.maxChargeVox,
    expiresAt: Math.floor(q.expiresAt.getTime() / 1000) }
}
// All quote fields are ASCII; recursively sorted JSON matches the Python digest contract.
function quoteHash(q) {
  const value = publicQuote(q)
  return createHash('sha256').update(JSON.stringify(value, Object.keys(value).sort())).digest('hex')
}
async function pricing() {
  if (await config.get('maintenance.mode')) fail('MAINTENANCE', 503)
  if (await config.get(ENABLED) !== true) fail('QUICK_UNAVAILABLE', 503)
  const price = await config.get(PRICE)
  if (!Number.isSafeInteger(price) || price < 0) fail('QUICK_PRICE_UNAVAILABLE', 503)
  return price
}
async function issue(fingerprint, body) {
  closed(body, fields)
  binding(body, fingerprint)
  const price = await pricing()
  const expiresAt = new Date((Math.floor(Date.now() / 1000) + 300) * 1000)
  const q = await Quote.create({ quoteId: randomUUID(), fingerprint, task: TASK,
    input_sha256: body.input_sha256, scope_sha256: body.scope_sha256,
    kinds: [...body.kinds].sort(), priceVox: price, maxChargeVox: price, expiresAt,
    purgeAt: new Date(expiresAt.getTime() + 24 * 60 * 60 * 1000) })
  return publicQuote(q)
}
// Lazy reservation import avoids its quoteHash dependency cycle.
const Device = require('../models/Device')
const contract = require('./quick-execution-contract')
const gateway = require('./ai-gateway.service')
function receipt(m) {
  const b = JSON.parse(m.binding)
  const state = m.state
  return { status: state === 'result' ? 'completed' : state === 'released' ? 'released' : state === 'reserved' ? 'reserved' : 'usage_unknown',
    jobId: m.jobId, quoteId: m.quoteId, consentId: b[6], quote_sha256: b[7],
    input_sha256: b[2], scope_sha256: b[3], kinds: b[4],
    priceVox: m.amount, maxChargeVox: m.amount, reservedVox: state === 'released' ? 0 : m.amount,
    creditCharged: state === 'result' ? m.amount : state === 'released' ? 0 : null,
    usage_status: state === 'result' ? 'completed' : ['reserved', 'released'].includes(state) ? 'not_sent' : 'unknown',
    response: state === 'result' ? m.result : null }
}
async function lookup(fingerprint, jobId) {
  if (typeof jobId !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(jobId)) fail('QUICK_INVALID_REQUEST')
  const d = await Device.findOne({ fingerprint }).select('+quickWalletOps').lean()
  return (d?.quickWalletOps || []).find(m => m.jobId === jobId)
}
async function status(fingerprint, body) {
  closed(body, ['jobId'])
  // Scoped repair only: never claim, release, resolve unknown or dispatch.
  const m = await lookup(fingerprint, body.jobId)
  if (!m) fail('QUICK_RESERVATION_NOT_FOUND', 404)
  await require('./quick-reservation.service').reconcile(fingerprint)
  return receipt(await lookup(fingerprint, body.jobId))
}
async function consume(fingerprint, body) {
  closed(body, ['request', 'quoteId', 'consent'])
  closed(body.consent, ['consentId', 'quote_sha256', 'jobId', 'accepted'])
  for (const value of [body.quoteId, body.consent.consentId, body.consent.jobId]) {
    if (typeof value !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(value)) fail('QUICK_INVALID_REQUEST')
  }
  if (body.consent.accepted !== true || typeof body.consent.quote_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(body.consent.quote_sha256)) fail('QUICK_CONSENT_REQUIRED')
  const r = contract.metadata(body.request, fingerprint)
  const b = Object.fromEntries(fields.map(k => [k, r[k]]))
  Object.assign(b, { quoteId: body.quoteId, consent: body.consent })
  const reservations = require('./quick-reservation.service')
  // Existing exact binding replay bypasses expiry/off/quota and never sends.
  const existing = await lookup(fingerprint, body.consent?.jobId)
  if (existing) return receipt(await reservations.reserve(fingerprint, b))
  // All configuration and quota checks occur before money/dispatch.
  await pricing()
  const execute = await gateway.prepareQuick()
  await require('./quick-execution-quota').admit(fingerprint, body.consent?.jobId)
  let m = await reservations.reserve(fingerprint, b)
  if (m.state !== 'reserved') return receipt(m)
  try {
    const c = await reservations.claimDispatch(fingerprint, m.jobId)
    if (!c.changed || c.reservation.state !== 'dispatch_claimed') return receipt(c.reservation)
    const result = await execute(r)
    const checked = contract.output(result.content, r, m.amount)
    return receipt((await reservations.recordResult(fingerprint, m.jobId, checked)).reservation)
  } catch (error) {
    // Lost claim acknowledgement may already be durable. Never send from catch.
    m = await lookup(fingerprint, m.jobId)
    if (m?.state === 'dispatch_claimed') {
      await reservations.markUsageUnknown(fingerprint, m.jobId)
    } else if (m?.state === 'reserved') {
      await reservations.release(fingerprint, m.jobId)
    }
    if (m) return receipt(await lookup(fingerprint, m.jobId))
    throw error
  }
}
module.exports = { issue, consume, status, quoteHash, ENABLED, PRICE }
