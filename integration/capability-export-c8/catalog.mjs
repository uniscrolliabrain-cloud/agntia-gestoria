// Source-only C8 candidate for the full Gestoria capability catalog.
// The host owns admission, permissions and credential resolution.
import { CATALOG_DIGEST } from './catalog.generated.mjs';
import { CONTRACTS, PACKAGE_META } from './catalog.contracts.generated.mjs';

const validId = value => typeof value === 'string' && /^[a-f0-9]{32}$/.test(value);
const nonempty = value => typeof value === 'string' && value.trim().length > 0;
const fail = code => { throw new Error(code); };
const MAX_INPUT_BYTES = 96 * 1024;

export function createGestoriaCatalogCandidate({ baseUrl, resolveBinding, fetchImpl = fetch }) {
  const origin = new URL(baseUrl);
  if (!['https:', 'http:'].includes(origin.protocol) || origin.username || origin.password ||
      origin.pathname !== '/' || origin.search || origin.hash ||
      (origin.protocol === 'http:' && !['localhost', '127.0.0.1', '[::1]'].includes(origin.hostname)))
    fail('GESTORIA_INVALID_ORIGIN');
  if (typeof resolveBinding !== 'function') fail('GESTORIA_BINDING_REQUIRED');
  // Manifiesto identico al que expone catalog.contracts_for_agent() en Python.
  const capabilities = CONTRACTS.map(contract => structuredClone(contract));
  const executors = Object.fromEntries(CONTRACTS.map(cap => [cap.id, async (input, ctx) => {
    if (!input || Object.getPrototypeOf(input) !== Object.prototype)
      fail('GESTORIA_INVALID_INPUT');
    for (const key of Reflect.ownKeys(input))
      if (typeof key !== 'string' || ['__proto__', 'constructor', 'prototype'].includes(key))
        fail('GESTORIA_INVALID_INPUT');
    let body;
    try { body = JSON.stringify(input); } catch { fail('GESTORIA_INVALID_INPUT'); }
    if (Buffer.byteLength(body, 'utf8') > MAX_INPUT_BYTES) fail('GESTORIA_INPUT_TOO_LARGE');
    if (!ctx || !nonempty(ctx.tenantId) || !nonempty(ctx.actorId) ||
        !nonempty(ctx.idempotencyKey) || !(ctx.signal instanceof AbortSignal))
      fail('GESTORIA_INVALID_CONTEXT');
    ctx.signal.throwIfAborted();
    const binding = await resolveBinding({ tenantId: ctx.tenantId, actorId: ctx.actorId, capabilityId: cap.id,
      idempotencyKey: ctx.idempotencyKey, signal: ctx.signal });
    if (!binding || binding.tenantId !== ctx.tenantId || binding.actorId !== ctx.actorId ||
        !validId(binding.companyId) || !nonempty(binding.serviceActorId) ||
        typeof binding.token !== 'string' || binding.token.length < 16)
      fail('GESTORIA_SCOPE_DENIED');
    const signal = AbortSignal.any([ctx.signal, AbortSignal.timeout(30000)]);
    const call = async (path, init) => {
      signal.throwIfAborted();
      const response = await fetchImpl(new URL(path, origin), {
        ...init, redirect: 'error', signal,
        headers: { Authorization: 'Bearer ' + binding.token, Accept: 'application/json', ...(init.headers || {}) },
      });
      if (!response.ok) fail('GESTORIA_HTTP_' + response.status);
      return response.json();
    };
    const status = await call('/api/status', { method: 'GET' });
    const actor = status?.actor;
    if (actor?.id !== binding.serviceActorId || actor.role !== 'viewer' ||
        !Array.isArray(actor.companies) || actor.companies.length !== 1 ||
        actor.companies[0] !== binding.companyId) fail('GESTORIA_CREDENTIAL_SCOPE_DENIED');
    const output = await call(
      '/api/companies/' + binding.companyId + '/capabilities/' + cap.id + '/run',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body },
    );
    const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);
    if (!isObject(output) || output.company_id !== binding.companyId ||
        output.capability_id !== cap.id || output.status !== 'ok' || !isObject(output.result))
      fail('GESTORIA_RESPONSE_SCOPE_DENIED');
    const flags = output.flags;
    if (!isObject(flags) || flags.official_filing !== false || flags.invoice_issuance !== false ||
        flags.journal_posting !== false || flags.firmado !== false ||
        flags.external_side_effects !== false || flags.persisted !== false)
      fail('GESTORIA_EFFECT_DENIED');
    signal.throwIfAborted();
    return { output };
  }]));
  return {
    manifest: { ...PACKAGE_META, catalogDigest: CATALOG_DIGEST, capabilities },
    executors,
  };
}
