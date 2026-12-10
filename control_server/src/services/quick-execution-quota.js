'use strict'
// Conservative admission quota, separate from financial evidence. Failed attempts
// retain slots. At most 128 lifetime admitted jobs, matching wallet capacity.
const mongoose = require('mongoose')
const config = require('./config.service')
const { fail } = require('./quick-execution-contract')
const schema = new mongoose.Schema({ _id: String, jobs: [String], days: [String] }, { versionKey: false })
const Gate = mongoose.models.QuickExecutionGate || mongoose.model('QuickExecutionGate', schema)
async function admit(fp, job) {
  const limit = await config.get('ai.quick_suggestions.daily_limit')
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 128) fail('QUICK_QUOTA_UNAVAILABLE', 503)
  const day = new Date().toISOString().slice(0, 10)
  try { await Gate.updateOne({ _id: fp }, { $setOnInsert: { jobs: [], days: [] } }, { upsert: true, writeConcern: { w: 1, j: true } }) }
  catch (e) { if (e.code !== 11000) throw e }
  const g = await Gate.findOneAndUpdate({ _id: fp, $or: [{ jobs: job }, { $expr: { $and: [
    { $lt: [{ $size: '$jobs' }, 128] },
    { $lt: [{ $size: { $filter: { input: '$days', as: 'd', cond: { $eq: ['$$d', day] } } } }, limit] },
  ] } }] }, [{ $set: {
    jobs: { $cond: [{ $in: [job, '$jobs'] }, '$jobs', { $concatArrays: ['$jobs', [{ $literal: job }]] }] },
    days: { $cond: [{ $in: [job, '$jobs'] }, '$days', { $concatArrays: ['$days', [day]] }] },
  } }], { new: true, writeConcern: { w: 1, j: true } }).lean()
  if (!g) fail('QUICK_QUOTA_EXCEEDED', 429)
}
module.exports = { admit }
