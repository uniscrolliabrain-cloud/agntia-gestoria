export class GestoriaError extends Error {
  status        ;
  detail         ;
  constructor(status        , detail         ) { super(typeof detail === 'string' ? detail : JSON.stringify(detail)); this.status = status; this.detail = detail; }
}
/** Keep tokens on the server. The backend enforces actor roles and company scope. */
export class Gestoria {
          baseUrl        ;
          token        ;
  constructor(baseUrl        , token        ) {
    this.baseUrl = baseUrl; this.token = token;
    const url = new URL(baseUrl);
    if (!['http:', 'https:'].includes(url.protocol)) throw new Error('Invalid service URL');
  }
  async request             (path        , body          , method = body === undefined ? 'GET' : 'POST')             {
    if (!path.startsWith('/api/') || path.includes('..') || path.includes('\\') || path.includes('#')) throw new Error('Invalid API path');
    const response = await fetch(new URL(path, this.baseUrl), {
      method, redirect: 'error', headers: { Authorization: `Bearer ${this.token}`, ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(30000),
    });
    const result = await response.json();
    if (!response.ok) throw new GestoriaError(response.status, result.detail ?? result);
    return result     ;
  }
  companies() { return this.request('/api/companies'); }
  obligations(companyId        ) { return this.request(`/api/companies/${id(companyId)}/obligations`); }
  dashboard(companyId        , year        ) { if (!Number.isInteger(year) || year < 2000 || year > 2100) throw new Error('Invalid year'); return this.request(`/api/companies/${id(companyId)}/dashboard?year=${year}`); }
  calculate(companyId        , input                         ) { return this.request(`/api/companies/${id(companyId)}/tax-calculations`, input); }
  createReport(companyId        , year        ) { return this.request(`/api/companies/${id(companyId)}/reports`, { year }); }
  cases(companyId        ) { return this.request(`/api/companies/${id(companyId)}/cases`); }
  createCase(companyId        , draft                         ) { return this.request(`/api/companies/${id(companyId)}/cases`, draft); }
  propose(companyId        , revision        ) { return this.request(`/api/companies/${id(companyId)}/generate-plan`, { revision }); }
  capabilities(filter                                                                          = {}) {
    const params = new URLSearchParams();
    for (const key of ['area', 'source', 'q']         ) {
      const value = filter[key];
      if (value === undefined) continue;
      if (typeof value !== 'string' || value.length < 1 || value.length > 100) throw new Error('Invalid capability filter');
      params.set(key, value);
    }
    if (filter.requires_odoo !== undefined) {
      if (typeof filter.requires_odoo !== 'boolean') throw new Error('Invalid capability filter');
      params.set('requires_odoo', String(filter.requires_odoo));
    }
    const query = params.toString();
    return this.request(`/api/capabilities${query ? '?' + query : ''}`);
  }
  capability(capability        ) { return this.request(`/api/capabilities/${capabilityId(capability)}`); }
  companyCapabilities(companyId        ) { return this.request(`/api/companies/${id(companyId)}/capabilities`); }
  runCapability(companyId        , capability        , input                          = {}) {
    if (input === null || typeof input !== 'object' || Array.isArray(input)) throw new Error('Invalid capability input');
    return this.request(`/api/companies/${id(companyId)}/capabilities/${capabilityId(capability)}/run`, input);
  }
}
export function id(value        ) { if (!/^[a-f0-9]{32}$/.test(value)) throw new Error('Invalid identifier'); return value; }
export function capabilityId(value        ) {
  if (typeof value !== 'string' || value.length > 190 || !/^(gestoria|odoo)(\.[a-z0-9_]+){2,5}$/.test(value))
    throw new Error('Invalid capability identifier');
  return value;
}
