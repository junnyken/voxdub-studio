'use strict'
const { createHash } = require('node:crypto')
const fail = (code = 'QUICK_INVALID_METADATA', statusCode = 400) => { throw Object.assign(new Error(code), { code, statusCode }) }
function closed(x, keys) {
  if (!x || typeof x !== 'object' || Array.isArray(x) || Object.keys(x).length !== keys.length || keys.some(k => !Object.hasOwn(x, k))) fail()
}
function canonical(x) {
  if (Array.isArray(x)) return '[' + x.map(canonical).join(',') + ']'
  if (x && typeof x === 'object') return '{' + Object.keys(x).sort().map(k => JSON.stringify(k) + ':' + canonical(x[k])).join(',') + '}'
  return JSON.stringify(x)
}
const hash = x => createHash('sha256').update(canonical(x)).digest('hex')
const hex = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x)
const id = x => typeof x === 'string' && /^[A-Za-z0-9_-]{1,64}$/.test(x)
const REASON = 'Metadata-only proposal; human review required.'
function metadata(r, fingerprint) {
  closed(r, ['task', 'user_id', 'base_revision', 'base_project_sha256', 'kinds', 'scope', 'scope_sha256', 'input_sha256'])
  if (Buffer.byteLength(JSON.stringify(r)) > 12000 || r.task !== 'quick_template_suggestions' || r.user_id !== fingerprint
    || !Number.isSafeInteger(r.base_revision) || r.base_revision < 0 || !hex(r.base_project_sha256)
    || !hex(r.input_sha256) || !hex(r.scope_sha256)) fail()
  if (!Array.isArray(r.kinds) || !r.kinds.length || r.kinds.length > 2 || new Set(r.kinds).size !== r.kinds.length
    || r.kinds.some(k => !['text', 'order'].includes(k))) fail('QUICK_METADATA_ONLY_KINDS')
  closed(r.scope, ['mode', 'text', 'media'])
  closed(r.scope.text, ['headline', 'cta'])
  if (r.scope.mode !== 'metadata-only') fail()
  for (const [k, max] of [['headline', 80], ['cta', 120]]) {
    const s = r.scope.text[k]
    if (typeof s !== 'string' || [...s].length > max || /[\u0000-\u001f\u007f]/.test(s)) fail()
  }
  if (!Array.isArray(r.scope.media) || !r.scope.media.length || r.scope.media.length > 8) fail()
  const ids = new Set()
  for (const m of r.scope.media) {
    closed(m, ['id', 'sha256', 'kind'])
    if (!id(m.id) || ids.has(m.id) || !hex(m.sha256) || !['image', 'video'].includes(m.kind)) fail()
    ids.add(m.id)
  }
  const { input_sha256, ...committed } = r
  if (hash(r.scope) !== r.scope_sha256 || hash(committed) !== input_sha256) fail('QUICK_BINDING_MISMATCH', 409)
  return r
}
function output(raw, r, amount) {
  if (typeof raw !== 'string' || Buffer.byteLength(raw) > 12000) fail('QUICK_INVALID_OUTPUT', 502)
  let o
  try { o = JSON.parse(raw) } catch { fail('QUICK_INVALID_OUTPUT', 502) }
  closed(o, ['suggestions'])
  if (!Array.isArray(o.suggestions) || o.suggestions.length > 3) fail('QUICK_INVALID_OUTPUT', 502)
  const targets = new Set(), ids = new Set(), media = r.scope.media.map(m => m.id)
  const refs = new Set(['text:headline', 'text:cta', ...media.map(k => 'media:' + k)])
  for (const s of o.suggestions) {
    closed(s, ['id', 'kind', 'reason', 'evidence_refs', 'patch'])
    if (!id(s.id) || ids.has(s.id) || !r.kinds.includes(s.kind) || s.reason !== REASON
      || !Array.isArray(s.evidence_refs) || !s.evidence_refs.length || s.evidence_refs.length > 10
      || new Set(s.evidence_refs).size !== s.evidence_refs.length || s.evidence_refs.some(v => !refs.has(v))) fail('QUICK_INVALID_OUTPUT', 502)
    ids.add(s.id)
    let target
    const p = s.patch
    if (s.kind === 'text') {
      closed(p, ['field', 'before', 'after'])
      if (!['headline', 'cta'].includes(p.field) || p.before !== r.scope.text[p.field] || typeof p.after !== 'string'
        || [...p.after].length > (p.field === 'headline' ? 80 : 120)
        || !(p.after === '' || s.evidence_refs.some(ref => ref.startsWith('text:') && r.scope.text[ref.slice(5)] === p.after))) fail('QUICK_INVALID_OUTPUT', 502)
      target = p.field
    } else {
      closed(p, ['before', 'after'])
      if (canonical(p.before) !== canonical(media) || !Array.isArray(p.after) || p.after.length !== media.length
        || new Set(p.after).size !== media.length || p.after.some(k => !media.includes(k))
        || media.some(k => !s.evidence_refs.includes('media:' + k))) fail('QUICK_INVALID_OUTPUT', 502)
      target = 'order'
    }
    if (targets.has(target)) fail('QUICK_INVALID_OUTPUT', 502)
    targets.add(target)
  }
  return { base_revision: r.base_revision, base_project_sha256: r.base_project_sha256,
    input_sha256: r.input_sha256, suggestions: o.suggestions, usage_status: 'completed', creditCharged: amount }
}
module.exports = { metadata, output, hash, closed, REASON, fail }
