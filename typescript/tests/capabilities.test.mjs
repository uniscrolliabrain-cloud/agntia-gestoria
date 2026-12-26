import test from 'node:test';
import assert from 'node:assert/strict';
import { Gestoria, capabilityId } from '../dist/index.js';

const cid = 'a'.repeat(32);
const originalFetch = globalThis.fetch;

function mockFetch(handler) {
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push({ url: String(url), opts });
    return handler(String(url), opts);
  };
  return calls;
}

test('capabilityId accepts catalog ids and rejects unsafe values', () => {
  assert.equal(capabilityId('gestoria.verifactu.huella_alta'), 'gestoria.verifactu.huella_alta');
  assert.equal(capabilityId('odoo.sale.order.list'), 'odoo.sale.order.list');
  for (const bad of ['', 'otra.cosa.a', 'gestoria..x', 'gestoria.verifactu', 'gestoria.a.b/../c', 'gestoria.' + 'a'.repeat(200) + '.b', 42]) {
    assert.throws(() => capabilityId(bad), /Invalid capability identifier/);
  }
});

test('list, detail and run use scoped endpoints', async () => {
  const calls = mockFetch(async (url, opts) => new Response(JSON.stringify({ ok: true, url, method: opts.method, body: opts.body }), { status: 200 }));
  try {
    const api = new Gestoria('https://gestoria.example', 'token');
    await api.capabilities();
    await api.capabilities({ area: 'fiscal', requires_odoo: true, q: 'modelo' });
    await api.capability('gestoria.fiscal.calendario');
    await api.companyCapabilities(cid);
    await api.runCapability(cid, 'gestoria.verifactu.huella_alta', { nif_emisor: '89890001K' });
    assert.equal(calls[0].url, 'https://gestoria.example/api/capabilities');
    assert.equal(calls[0].opts.method, 'GET');
    assert.equal(calls[1].url, 'https://gestoria.example/api/capabilities?area=fiscal&q=modelo&requires_odoo=true');
    assert.equal(calls[2].url, 'https://gestoria.example/api/capabilities/gestoria.fiscal.calendario');
    assert.equal(calls[3].url, `https://gestoria.example/api/companies/${cid}/capabilities`);
    assert.equal(calls[4].url, `https://gestoria.example/api/companies/${cid}/capabilities/gestoria.verifactu.huella_alta/run`);
    assert.equal(calls[4].opts.method, 'POST');
    assert.equal(calls[4].opts.body, JSON.stringify({ nif_emisor: '89890001K' }));
    assert.equal(calls[4].opts.headers.Authorization, 'Bearer token');
    assert.throws(() => api.runCapability('bad', 'gestoria.fiscal.calendario'), /Invalid identifier/);
    assert.throws(() => api.runCapability(cid, 'gestoria.fiscal.calendario', []), /Invalid capability input/);
    assert.throws(() => api.capabilities({ area: '' }), /Invalid capability filter/);
    assert.throws(() => api.capabilities({ q: 'x'.repeat(101) }), /Invalid capability filter/);
  } finally { globalThis.fetch = originalFetch; }
});

test('API error codes surface as GestoriaError', async () => {
  mockFetch(async () => new Response(JSON.stringify({ code: 'capability_unavailable', message: 'no' }), { status: 424 }));
  try {
    const api = new Gestoria('https://gestoria.example', 'token');
    await assert.rejects(api.runCapability(cid, 'odoo.sale.order.list'), err => err.status === 424 && err.detail?.code === 'capability_unavailable');
  } finally { globalThis.fetch = originalFetch; }
});
