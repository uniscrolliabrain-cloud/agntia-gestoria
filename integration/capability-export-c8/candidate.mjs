// Source-only C8 candidate. The host owns admission, permissions and credential resolution.
const operations = [
  ['gestoria.cases.read', 'cases', 'Read internal case records', 'medium'],
  ['gestoria.tax-records.read', 'tax-records', 'Read economic records without inferring deductibility', 'high'],
  ['gestoria.tax-calculations.read', 'tax-calculations', 'Read saved calculations and stale-data indicators', 'high'],
];
const validId = value => typeof value === 'string' && /^[a-f0-9]{32}$/.test(value);
const nonempty = value => typeof value === 'string' && value.trim().length > 0;
const fail = code => { throw new Error(code); };
export function createGestoriaCandidate({ baseUrl, resolveBinding, fetchImpl = fetch }) {
  const origin = new URL(baseUrl);
  if (!['https:', 'http:'].includes(origin.protocol) || origin.username || origin.password ||
      origin.pathname !== '/' || origin.search || origin.hash ||
      (origin.protocol === 'http:' && !['localhost','127.0.0.1','[::1]'].includes(origin.hostname)))
    fail('GESTORIA_INVALID_ORIGIN');
  if (typeof resolveBinding !== 'function') fail('GESTORIA_BINDING_REQUIRED');
  const capabilities = operations.map(([id, path, description, risk]) => ({
    id, version: '1.0.0', name: id, description, kind: 'tool',
    inputs: { type: 'object', properties: {}, additionalProperties: false },
    outputs: { type: 'array', items: { type: 'object' } },
    preconditions: ['Host-authorized tenant and actor binding', 'Single-company viewer credential'],
    sideEffects: [{ kind: 'read', target: 'gestoria:' + path, reversible: false }],
    permissions: [id], risk, idempotency: 'idempotent', retryable: false,
    compensatable: false, requiresApproval: false, tags: ['gestoria', 'source-candidate'],
  }));
  const executors = Object.fromEntries(operations.map(([id, path]) => [id, async (input, ctx) => {
    if (!input || Object.getPrototypeOf(input) !== Object.prototype || Reflect.ownKeys(input).length)
      fail('GESTORIA_INVALID_INPUT');
    if (!ctx || !nonempty(ctx.tenantId) || !nonempty(ctx.actorId) ||
        !nonempty(ctx.idempotencyKey) || !(ctx.signal instanceof AbortSignal))
      fail('GESTORIA_INVALID_CONTEXT');
    ctx.signal.throwIfAborted();
    const binding = await resolveBinding({ tenantId: ctx.tenantId, actorId: ctx.actorId, capabilityId: id,
      idempotencyKey: ctx.idempotencyKey, signal: ctx.signal });
    if (!binding || binding.tenantId !== ctx.tenantId || binding.actorId !== ctx.actorId ||
        !validId(binding.companyId) || !nonempty(binding.serviceActorId) ||
        typeof binding.token !== 'string' || binding.token.length < 16)
      fail('GESTORIA_SCOPE_DENIED');
    const signal = AbortSignal.any([ctx.signal, AbortSignal.timeout(30000)]);
    const read = async path => {
      signal.throwIfAborted();
      const response = await fetchImpl(new URL(path, origin), {
        method: 'GET', redirect: 'error', signal,
        headers: { Authorization: 'Bearer ' + binding.token, Accept: 'application/json' },
      });
      if (!response.ok) fail('GESTORIA_HTTP_' + response.status);
      return response.json();
    };
    const status = await read('/api/status');
    const actor = status?.actor;
    if (actor?.id !== binding.serviceActorId || actor.role !== 'viewer' ||
        !Array.isArray(actor.companies) || actor.companies.length !== 1 ||
        actor.companies[0] !== binding.companyId) fail('GESTORIA_CREDENTIAL_SCOPE_DENIED');
    const output = await read('/api/companies/' + binding.companyId + '/' + path);
    if (!Array.isArray(output) || output.some(row => !row || typeof row !== 'object' ||
        Array.isArray(row) || row.company_id !== binding.companyId))
      fail('GESTORIA_RESPONSE_SCOPE_DENIED');
    signal.throwIfAborted();
    return { output };
  }]));
  return { manifest: { packageName: '@agntia/gestoria', version: '0.1.0',
    contractVersion: 1, origin: 'uniscrolliabrain-cloud/agntia-gestoria', capabilities }, executors };
}
