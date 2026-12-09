'use strict'
const mongoose = require('mongoose')
const integer = { validator: Number.isSafeInteger, message: 'Expected safe integer' }
const schema = new mongoose.Schema({
  quoteId: { type: String, required: true, unique: true },
  fingerprint: { type: String, required: true },
  task: { type: String, required: true, enum: ['quick_template_suggestions'] },
  input_sha256: { type: String, required: true },
  scope_sha256: { type: String, required: true },
  kinds: [{ type: String, enum: ['text', 'order', 'crop'] }],
  priceVox: { type: Number, required: true, min: 0, validate: integer },
  maxChargeVox: { type: Number, required: true, min: 0, validate: integer },
  expiresAt: { type: Date, required: true },
  // TTL is cleanup only. Application checks expiresAt on every use, including replay.
  purgeAt: { type: Date, required: true },
  state: { type: String, enum: ['issued', 'consumed'], default: 'issued' },
  jobId: String,
  consentId: String,
}, { timestamps: true, strict: 'throw' })
schema.index({ purgeAt: 1 }, { expireAfterSeconds: 0 })
// One job cannot consume two quotes, even across server processes.
schema.index({ fingerprint: 1, jobId: 1 }, {
  unique: true, partialFilterExpression: { jobId: { $type: 'string' } },
})
module.exports = mongoose.models.QuickSuggestionQuote || mongoose.model('QuickSuggestionQuote', schema)
