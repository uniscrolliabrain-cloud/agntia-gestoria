import test from 'node:test';
import assert from 'node:assert/strict';
import { createGestoriaCatalogCandidate } from './catalog.mjs';
import { CAPABILITIES, CATALOG_DIGEST } from './catalog.generated.mjs';

const companyId = 'a'.repeat(32);
const ctx = { tenantId: 'tenant-a', actorId: 'actor-a', idempotencyKey: 'claim-1', signal: new AbortController().signal };
const binding = { tenantId: ctx.tenantId, actorId: ctx.actorId, companyId, serviceActorId: 'viewer-a', token: 'synthetic-token-1234' };
const flags = { official_filing: false, invoice_issuance: false, journal_posting: false, firmado: false, external_side_effects: false, persisted: false };

function setup({ bind = binding, actor = { id: 'viewer-a', role: 'viewer', companies: [companyId] }, status = 200, reply, statusReply } = {}) {
  const calls = [];
  const pkg = createGestoriaCatalogCandidate({
    baseUrl: 'https://gestoria.invalid', resolveBinding: async () => bind,
    fetchImpl: async (url, opts) => {
      calls.push({ path: url.pathname, opts });
      if (url.pathname === '/api/status')
        return new Response(JSON.stringify(statusReply ? statusReply(url) : { actor }), { status });
      const id = url.pathname.split('/').at(-2);
      const body = JSON.parse(opts.body || '{}');
      return new Response(JSON.stringify(reply ? reply({ id, body }) : {
        company_id: companyId, capability_id: id, catalog_version: '1.0.0', status: 'ok',
        result: { echo: body }, flags, notice: 'prueba',
      }), { status });
    },
  });
  return { pkg, calls, run: (id, input = {}, context = ctx) => pkg.executors[id](input, context) };
}

test('manifest exposes the whole catalog and matches executors', () => {
  const { pkg } = setup();
  assert.ok(CAPABILITIES.length >= 100);
  assert.equal(CAPABILITIES.length, 167);
  assert.equal(CATALOG_DIGEST.length, 64);
  assert.deepEqual(pkg.manifest.capabilities.map(x => x.id), CAPABILITIES.map(x => x.id));
  assert.deepEqual(Object.keys(pkg.executors), CAPABILITIES.map(x => x.id));
  assert.equal(pkg.manifest.contractVersion, 1);
  assert.equal(pkg.manifest.packageName, 'agntia-gestoria');
});

test('all catalog capabilities call the scoped POST and keep read-only flags', async () => {
  const { pkg, calls } = setup();
  for (const cap of CAPABILITIES) {
    const result = await pkg.executors[cap.id]({ filtro: 'x' }, ctx);
    assert.equal(result.output.company_id, companyId);
    assert.equal(result.output.capability_id, cap.id);
    assert.deepEqual(result.output.flags, flags);
  }
  assert.equal(calls.length, CAPABILITIES.length * 2);
  const posts = calls.filter(c => c.opts.method === 'POST');
  assert.equal(posts.length, CAPABILITIES.length);
  assert.ok(posts.every(c => c.opts.redirect === 'error'));
  assert.ok(posts.every(c => c.opts.headers['Content-Type'] === 'application/json'));
  assert.ok(calls.every(c => c.opts.headers.Authorization === 'Bearer ' + binding.token));
  assert.ok(posts.every(c => c.path.includes('/api/companies/' + companyId + '/capabilities/')));
  const contrato = pkg.manifest.capabilities.find(c => c.id === 'gestoria.verifactu.registro_alta');
  assert.deepEqual(contrato.tags, ['verifactu', 'gestoria', 'requires_odoo'].filter(t => contrato.tags.includes(t)));
  assert.ok(contrato.tags.includes('verifactu') && contrato.tags.includes('gestoria'));
  assert.equal(contrato.risk, 'high');
  assert.ok(pkg.manifest.capabilities.every(c => c.sideEffects.length === 1 && c.sideEffects[0].kind === 'read' && c.sideEffects[0].target === 'agntia-gestoria' && c.requiresApproval === false));
});

test('rejects caller-controlled scope and dangerous keys before I/O', async () => {
  const { run, calls } = setup();
  await assert.rejects(run('gestoria.verifactu.huella_alta', []), /INVALID_INPUT/);
  await assert.rejects(run('gestoria.verifactu.huella_alta', null), /INVALID_INPUT/);
  await assert.rejects(run('gestoria.verifactu.huella_alta', JSON.parse('{"__proto__":{"x":1}}')), /INVALID_INPUT/);
  await assert.rejects(run('gestoria.verifactu.huella_alta', { constructor: 'x' }), /INVALID_INPUT/);
  assert.equal(calls.length, 0);
});

test('rejects oversized input', async () => {
  const { run, calls } = setup();
  await assert.rejects(run('gestoria.fiscal.calendario', { texto: 'x'.repeat(100 * 1024) }), /INPUT_TOO_LARGE/);
  assert.equal(calls.length, 0);
});

test('rejects cross-tenant and cross-actor bindings before I/O', async () => {
  for (const bad of [{ ...binding, tenantId: 'tenant-b' }, { ...binding, actorId: 'actor-b' }, { ...binding, companyId: 'nope' }, { ...binding, token: 'short' }]) {
    const { run, calls } = setup({ bind: bad });
    await assert.rejects(run('gestoria.verifactu.huella_alta'), /SCOPE_DENIED/);
    assert.equal(calls.length, 0);
  }
});

test('rejects privileged, wildcard or wrong-actor credentials', async () => {
  for (const actor of [
    { id: 'viewer-a', role: 'owner', companies: [companyId] },
    { id: 'viewer-a', role: 'viewer', companies: ['*'] },
    { id: 'viewer-b', role: 'viewer', companies: [companyId] },
    { id: 'viewer-a', role: 'viewer', companies: [companyId, 'b'.repeat(32)] },
  ]) {
    const { run, calls } = setup({ actor });
    await assert.rejects(run('gestoria.verifactu.huella_alta'), /CREDENTIAL_SCOPE_DENIED/);
    assert.equal(calls.length, 1);
  }
});

test('rejects cross-company result, wrong capability and missing result', async () => {
  for (const reply of [
    ({ id }) => ({ company_id: 'b'.repeat(32), capability_id: id, status: 'ok', result: {}, flags }),
    ({ id }) => ({ company_id: companyId, capability_id: 'gestoria.verifactu.huella_alta', status: 'ok', result: {}, flags }),
    ({ id }) => ({ company_id: companyId, capability_id: id, status: 'ok', result: null, flags }),
    ({ id }) => ({ company_id: companyId, capability_id: id, status: 'error', result: {}, flags }),
  ]) {
    const { run } = setup({ reply });
    await assert.rejects(run('gestoria.fiscal.calendario'), /RESPONSE_SCOPE_DENIED/);
  }
});

test('rejects promoted effects even with a 200 response', async () => {
  for (const key of Object.keys(flags)) {
    const { run } = setup({ reply: ({ id }) => ({ company_id: companyId, capability_id: id, status: 'ok', result: {}, flags: { ...flags, [key]: true } }) });
    await assert.rejects(run('gestoria.fiscal.calendario'), /EFFECT_DENIED/);
  }
  const { run } = setup({ reply: ({ id }) => ({ company_id: companyId, capability_id: id, status: 'ok', result: {}, flags: null }) });
  await assert.rejects(run('gestoria.fiscal.calendario'), /EFFECT_DENIED/);
});

test('provider errors, closed Odoo and aborted claims are not success', async () => {
  for (const status of [503, 424, 404, 401]) {
    const { run } = setup({ status });
    await assert.rejects(run('odoo.sale.order.list'), new RegExp('HTTP_' + status));
  }
  const controller = new AbortController();
  controller.abort();
  const { run, calls } = setup();
  await assert.rejects(run('gestoria.fiscal.calendario', {}, { ...ctx, signal: controller.signal }));
  assert.equal(calls.length, 0);
});

test('status endpoint is read before running and invalid origins are rejected', async () => {
  const { run, calls } = setup({ status: 500 });
  await assert.rejects(run('gestoria.fiscal.calendario'), /HTTP_500/);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].path, '/api/status');
  for (const baseUrl of ['http://example.org', 'https://user:pass@gestoria.invalid', 'https://gestoria.invalid/api']) {
    assert.throws(() => createGestoriaCatalogCandidate({ baseUrl, resolveBinding: async () => binding }), /INVALID_ORIGIN/);
  }
  const local = createGestoriaCatalogCandidate({ baseUrl: 'http://127.0.0.1:8010', resolveBinding: async () => binding });
  assert.ok(Object.keys(local.executors).length === CAPABILITIES.length);
});
