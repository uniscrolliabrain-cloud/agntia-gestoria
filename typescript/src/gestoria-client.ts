/**
 * Cliente TypeScript mínimo para capacidades de Gestoría (A02).
 * Determinista. El host autentica y autoriza.
 */

export interface LineaPresupuesto {
  descripcion: string;
  cantidad: number;
  precio_unitario: number;
}

export interface Presupuesto {
  id: string;
  cliente: string;
  lineas: LineaPresupuesto[];
  total: number;
  estado: "draft" | "reviewed" | "approved" | "rejected";
}

export interface FacturaBorrador {
  id: string;
  presupuesto_id: string;
  total: number;
  estado: "draft";
}

export class GestoriaClient {
  constructor(private baseUrl: string, private token: string) {}

  async createPresupuesto(input: {
    cliente: string;
    lineas: LineaPresupuesto[];
    validez_dias?: number;
    notas?: string;
  }): Promise<Presupuesto> {
    const res = await fetch(`${this.baseUrl}/api/capacidades/presupuesto`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${this.token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(input),
    });
    if (!res.ok) throw new Error(`createPresupuesto failed: ${res.status}`);
    return res.json();
  }

  async approvePresupuesto(id: string): Promise<Presupuesto> {
    const res = await fetch(`${this.baseUrl}/api/capacidades/presupuesto/${id}/approve`, {
      method: "POST",
      headers: { Authorization: `Bearer ${this.token}` },
    });
    if (!res.ok) throw new Error(`approvePresupuesto failed: ${res.status}`);
    return res.json();
  }

  async createFacturaDraft(presupuestoId: string): Promise<FacturaBorrador> {
    const res = await fetch(`${this.baseUrl}/api/capacidades/factura/draft`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${this.token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ presupuesto_id: presupuestoId }),
    });
    if (!res.ok) throw new Error(`createFacturaDraft failed: ${res.status}`);
    return res.json();
  }
}
