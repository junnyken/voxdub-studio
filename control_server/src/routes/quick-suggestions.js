'use strict'
const service = require('../services/quick-suggestion.service')
const { requireDevice } = require('../middleware/auth.middleware')
module.exports = async function quickSuggestions(fastify) {
  fastify.addHook('preHandler', requireDevice)
  for (const [path, action] of [['/quick-suggestion-quotes', service.issue], ['/quick-suggestions', service.consume]]) {
    fastify.post(path, { bodyLimit: 8192,
      config: { rateLimit: { max: 20, timeWindow: '1 minute' } },
    }, async (request, reply) => {
      try {
        const result = await action(request.device.fingerprint, request.body)
        return reply.code(result.status === 'unavailable' ? 503 : 200).send(result)
      } catch (err) {
        if (err.code && err.statusCode) return reply.code(err.statusCode).send({ status: 'unavailable', code: err.code })
        throw err
      }
    })
  }
}
