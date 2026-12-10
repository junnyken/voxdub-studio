'use strict'

// QT4 feasibility evidence: these tests characterize the existing hold API.
// They deliberately do not enable quick execution or call any provider.
const { setTestEnv, startDb, stopDb, clearDb } = require('./helpers/db')
setTestEnv()
const { test, before, after, beforeEach } = require('node:test')
const assert = require('node:assert/strict')
const Device = require('../src/models/Device')
const CreditHold = require('../src/models/CreditHold')
const CreditLedger = require('../src/models/CreditLedger')
const holds = require('../src/services/hold.service')
const config = require('../src/services/config.service')
before(async () => {
  await startDb()
  await Promise.all([CreditHold.init(), CreditLedger.init()])
})
after(stopDb)
beforeEach(async () => { await clearDb(); config.invalidate() })

test('existing hold cannot reserve an exact quick quote cap', async () => {
  const fingerprint = 'a'.repeat(64)
  await Device.create({ fingerprint, balance: 1000 })
  const { hold } = await holds.createHold({ fingerprint, holdId: 'quick-boundary',
    sentences: 1, maxChargeVox: 7 })
  // Unknown maxChargeVox is ignored by the dubbing hold API.
  assert.equal(hold.estimatedVox, 32)
  assert.equal((await Device.findOne({ fingerprint })).balance, 968)
  await holds.accrue({ fingerprint, holdId: hold.holdId, jobId: 'quick-job',
    action: 'quick_template_suggestions', vox: 100 })
  const current = await CreditHold.findOne({ holdId: hold.holdId }).lean()
  assert.equal(current.usedVox, 100)
  assert.ok(current.usedVox > current.estimatedVox)
  // usedVox is internal accounting, not a provider spend authorization cap.
})

test('hold creation failure after ledger write has no resumable hold', async (t) => {
  const fingerprint = 'b'.repeat(64)
  await Device.create({ fingerprint, balance: 1000 })
  const args = { fingerprint, holdId: 'quick-persist-failure', sentences: 1 }
  const create = t.mock.method(CreditHold, 'create', async () => {
    throw new Error('injected hold persistence failure')
  })
  await assert.rejects(holds.createHold(args), /injected hold persistence failure/)
  create.mock.restore()
  assert.equal(await CreditHold.countDocuments({ holdId: args.holdId }), 0)
  assert.equal(await CreditLedger.countDocuments({ idempotencyKey: `hold-${args.holdId}` }), 1)
  assert.equal((await Device.findOne({ fingerprint })).balance, 968)
  await assert.rejects(holds.createHold(args), { code: 'HOLD_CONFLICT' })
  assert.equal((await Device.findOne({ fingerprint })).balance, 968)
  assert.equal(await CreditHold.countDocuments({ holdId: args.holdId }), 0)
})
