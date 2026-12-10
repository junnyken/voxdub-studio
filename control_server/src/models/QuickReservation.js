'use strict'
const mongoose = require('mongoose')
// Durable projection of the wallet marker. No TTL: financial identities survive quote expiry.
const schema = new mongoose.Schema({
  opId: { type: String, required: true, unique: true },
  fingerprint: { type: String, required: true },
  jobId: { type: String, required: true },
  quoteId: { type: String, required: true },
  revision: { type: Number, required: true },
  state: { type: String, required: true, enum: ['reserved', 'dispatch_claimed', 'result', 'usage_unknown', 'released'] },
  evidence: { type: mongoose.Schema.Types.Mixed, required: true },
}, { timestamps: true, strict: 'throw' })
schema.index({ fingerprint: 1, jobId: 1 }, { unique: true })
schema.index({ fingerprint: 1, quoteId: 1 }, { unique: true })
module.exports = mongoose.models.QuickReservation || mongoose.model('QuickReservation', schema)
