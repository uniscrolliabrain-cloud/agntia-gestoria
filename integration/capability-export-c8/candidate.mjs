// Source-only C8 candidate. The host owns admission, permissions and credential resolution.
const operations = [
  ['gestoria.cases.read', 'cases', 'Read internal case records', 'medium'],
  ['gestoria.tax-records.read', 'tax-records', 'Read economic records without inferring deductibility', 'high'],
  ['gestoria.tax-calculations.read', 'tax-calculations', 'Read saved calculations and stale-data indicators', 'high'],
  ['gestoria.documents.read', 'documents', 'Read original document metadata, not document contents', 'high'],
  ['gestoria.tax-preparations.read', 'tax-preparations', 'Read preparation snapshots and blockers, not official returns', 'high'],
  ['gestoria.invoice-drafts.read', 'invoice-drafts', 'Read internal invoice drafts, not issued invoices', 'high'],
  ['gestoria.journal-drafts.read', 'journal-drafts', 'Read internal journal drafts, not posted entries', 'high'],
  ['gestoria.obligations.read', 'obligations', 'Read proposed obligations and nominal dates requiring review', 'medium', 'object'],
  ['gestoria.odoo.health.read', 'integrations/odoo/health', 'Read persisted Odoo connection capability evidence', 'medium', 'odoo'],
  ['gestoria.odoo.briefing.read', 'integrations/odoo/briefing', 'Read persisted integration briefing, not live ERP certification', 'high', 'briefing'],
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
  const capabilities = operations.map(([id, path, description, risk, shape = 'array']) => ({
    id, version: '1.0.0', name: id, description, kind: 'tool',
    inputs: { type: 'object', properties: {}, additionalProperties: false },
    outputs: shape === 'array' ? { type: 'array', items: { type: 'object' } } : { type: 'object' },
    preconditions: ['Host-authorized tenant and actor binding', 'Single-company viewer credential'],
    sideEffects: [{ kind: 'read', target: 'gestoria:' + path, reversible: false }],
    permissions: [id], risk, idempotency: 'idempotent', retryable: false,
    compensatable: false, requiresApproval: false, tags: ['gestoria', 'source-candidate'],
  }));
  const executors = Object.fromEntries(operations.map(([id, path, , , shape = 'array']) => [id, async (input, ctx) => {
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
    const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);
    const scoped = row => isObject(row) && row.company_id === binding.companyId;
    const scopedConnection = row => isObject(row) &&
      row.gestoria_company_id === binding.companyId && row.tenant_id === ctx.tenantId &&
      row.provider === 'odoo_community';
    const valid = shape === 'array' ? Array.isArray(output) && output.every(scoped)
      : shape === 'object' ? scoped(output) && Array.isArray(output.obligations)
      : shape === 'odoo' ? scopedConnection(output)
      : shape === 'briefing' ? scoped(output) && scopedConnection(output.connection)
      : false;
    if (!valid) fail('GESTORIA_RESPONSE_SCOPE_DENIED');
    signal.throwIfAborted();
    return { output };
  }]));
  return { manifest: { packageName: '@agntia/gestoria', version: '0.1.0',
    contractVersion: 1, origin: 'uniscrolliabrain-cloud/agntia-gestoria', capabilities }, executors };
}
