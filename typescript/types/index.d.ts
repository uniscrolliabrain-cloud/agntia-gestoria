export declare class GestoriaError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown);
}
export interface CapabilitySummary {
  id: string;
  title: string;
  summary: string;
  area: string;
  source: 'gestoria' | 'odoo19';
  kind: string;
  risk: string;
  requires_odoo: boolean;
  odoo_module: string | null;
}
export interface CapabilityCatalog {
  catalog_version: string;
  digest: string;
  count: number;
  total: number;
  counts: Record<string, number>;
  areas: string[];
  notice: string;
  capabilities: CapabilitySummary[];
}
export interface CapabilityRunResult {
  company_id: string;
  capability_id: string;
  capability_version: string;
  status: 'ok';
  result: Record<string, unknown>;
  evidence: Record<string, unknown>;
  flags: Record<string, boolean>;
  notice: string;
}
export declare class Gestoria {
  constructor(baseUrl: string, token: string);
  request<T = unknown>(path: string, body?: unknown, method?: string): Promise<T>;
  companies(): Promise<unknown>;
  obligations(companyId: string): Promise<unknown>;
  dashboard(companyId: string, year: number): Promise<unknown>;
  calculate(companyId: string, input: Record<string, unknown>): Promise<unknown>;
  createReport(companyId: string, year: number): Promise<unknown>;
  cases(companyId: string): Promise<unknown>;
  createCase(companyId: string, draft: Record<string, unknown>): Promise<unknown>;
  propose(companyId: string, revision: number): Promise<unknown>;
  capabilities(filter?: { area?: string; source?: string; requires_odoo?: boolean; q?: string }): Promise<CapabilityCatalog>;
  capability(capability: string): Promise<CapabilitySummary & Record<string, unknown>>;
  companyCapabilities(companyId: string): Promise<CapabilityCatalog & { company_id: string }>;
  runCapability(companyId: string, capability: string, input?: Record<string, unknown>): Promise<CapabilityRunResult>;
}
export declare function id(value: string): string;
export declare function capabilityId(value: string): string;
