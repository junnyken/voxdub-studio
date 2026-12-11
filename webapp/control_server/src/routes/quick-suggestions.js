'use strict'
const service = require('../services/quick-suggestion.service')
const { requireDevice } = require('../middleware/auth.middleware')
module.exports = async function quickSuggestions(fastify) {
  fastify.addHook('preHandler', requireDevice)
  for (const [path, action] of [['/quick-suggestion-quotes', service.issue], ['/quick-suggestions', service.consume], ['/quick-suggestion-status', service.status]]) {
    fastify.post(path, { bodyLimit: 16384,
      config: { rateLimit: { max: 20, timeWindow: '1 minute' } },
    }, async (request, reply) => {
      try {
        const result = await action(request.device.fingerprint, request.body)
        return reply.code(result.status === 'unavailable' ? 503 : 200).send(result)
      } catch (err) {
        if (typeof err.code === 'string' && (err.code.startsWith('QUICK_') || err.statusCode)) return reply.code(err.statusCode || 409).send({ status: 'unavailable', code: err.code })
        throw err
      }
    })
  }
}
