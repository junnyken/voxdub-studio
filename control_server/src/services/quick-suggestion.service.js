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
  if (!Array.isArray(body.kinds) || !body.kinds.length || body.kinds.length > 3
      || body.kinds.some(k => !['text', 'order', 'crop'].includes(k))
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
function unavailable() {
  return { status: 'unavailable', code: 'QUICK_EXECUTION_UNAVAILABLE',
    usage_status: 'not_sent', creditCharged: 0 }
}
async function consume(fingerprint, body) {
  closed(body, [...fields, 'quoteId', 'consent'])
  binding(body, fingerprint)
  closed(body.consent, ['consentId', 'quote_sha256', 'jobId', 'accepted'])
  const c = body.consent
  for (const v of [body.quoteId, c.consentId, c.jobId]) {
    if (typeof v !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(v)) fail('QUICK_INVALID_REQUEST')
  }
  if (c.accepted !== true) fail('QUICK_CONSENT_REQUIRED')
  const q = await Quote.findOne({ quoteId: body.quoteId, fingerprint }).lean()
  if (!q) fail('QUICK_QUOTE_NOT_FOUND', 404)
  if (q.expiresAt.getTime() <= Date.now()) fail('QUICK_QUOTE_EXPIRED', 409)
  if (q.task !== body.task || q.input_sha256 !== body.input_sha256
      || q.scope_sha256 !== body.scope_sha256
      || JSON.stringify(q.kinds) !== JSON.stringify([...body.kinds].sort())
      || c.quote_sha256 !== quoteHash(q)) fail('QUICK_BINDING_MISMATCH', 409)
  const price = await pricing()
  if (price !== q.priceVox || q.priceVox !== q.maxChargeVox) fail('QUICK_PRICE_CHANGED', 409)
  // This is ONLY an unavailable receipt, not a reservation or permission to bill.
  // Do not put provider calls after this CAS: real execution needs a capped billing state machine.
  let won
  try {
    won = await Quote.findOneAndUpdate({ _id: q._id, state: 'issued', expiresAt: { $gt: new Date() } },
      { $set: { state: 'consumed', jobId: c.jobId, consentId: c.consentId } }, { new: true }).lean()
  } catch (err) {
    if (err.code === 11000) fail('QUICK_JOB_CONFLICT', 409)
    throw err
  }
  if (!won) {
    const current = await Quote.findById(q._id).lean()
    if (!current || current.expiresAt.getTime() <= Date.now()) fail('QUICK_QUOTE_EXPIRED', 409)
    if (current.jobId !== c.jobId || current.consentId !== c.consentId) fail('QUICK_QUOTE_USED', 409)
  }
  return unavailable()
}
module.exports = { issue, consume, quoteHash, ENABLED, PRICE }
