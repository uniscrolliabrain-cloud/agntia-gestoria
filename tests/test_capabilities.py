import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from agntia_gestoria.app import create_app
from agntia_gestoria.capabilities import catalog
from agntia_gestoria.capabilities.runtime import HANDLERS


class Catalogo(unittest.TestCase):
    def test_minimo_100_capacidades_y_odoo(self):
        data = catalog.catalog()
        caps = data["capabilities"]
        self.assertGreaterEqual(len(caps), 100)
        self.assertEqual(data["counts"]["total"], len(caps))
        ids = [c["id"] for c in caps]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({c["id"] for c in caps}, set(HANDLERS))
        self.assertGreaterEqual(data["counts"]["odoo19"], 60)
        self.assertGreaterEqual(data["counts"]["requires_odoo"], 40)
        for area in ("verifactu", "fiscal", "facturacion", "contabilidad", "laboral", "legal", "empresa", "odoo"):
            self.assertIn(area, data["areas"])
            self.assertTrue(any(c["area"] == area for c in caps), area)
        self.assertTrue(any(c["id"] == "gestoria.verifactu.huella_alta" for c in caps))
        self.assertTrue(any(c["id"] == "gestoria.verifactu.registro_alta" for c in caps))
        self.assertTrue(any(c["id"] == "gestoria.verifactu.qr_url" for c in caps))
        self.assertTrue(any(c["id"].startswith("odoo.") and c["source"] == "odoo19" for c in caps))
        for cap in caps:
            self.assertLessEqual(len(cap["id"]), 200)
            self.assertTrue(1 <= len(cap["title"]) <= 200)
            self.assertTrue(cap["summary"])
            self.assertIn(cap["kind"], ("calculation", "preparation", "read", "check"))
            self.assertIn(cap["source"], ("gestoria", "odoo19"))
            if cap["requires_odoo"]:
                self.assertTrue(cap["odoo_module"])

    def test_modulos_odoo_referenciados_existen_en_catalogo_19(self):
        modulos = set(json.loads(
            __import__("importlib").resources.files("agntia_gestoria").joinpath("data/odoo19_modules.json").read_text(encoding="utf-8")
        )["modules"])
        self.assertEqual(len(modulos), 674)
        for cap in catalog.capabilities():
            if cap["odoo_module"]:
                self.assertIn(cap["odoo_module"], modulos, cap["id"])

    def test_contrato_c8_para_agente(self):
        manifest = catalog.contracts_for_agent()
        self.assertEqual(manifest["packageName"], "agntia-gestoria")
        self.assertEqual(manifest["contractVersion"], 1)
        self.assertEqual(len(manifest["capabilities"]), catalog.catalog()["counts"]["total"])
        caps = manifest["capabilities"]
        self.assertEqual(len({c["id"] for c in caps}), len(caps))
        for c in caps:
            self.assertEqual(c["kind"], "tool")
            self.assertEqual(c["requiresApproval"], False)
            self.assertEqual(c["idempotency"], "idempotent")
            self.assertTrue(c["sideEffects"])
            self.assertTrue(all(e["kind"] == "read" for e in c["sideEffects"]))
            self.assertLessEqual(len(c["description"]), 2000)
            self.assertLessEqual(len(c["tags"]), 50)


class VeriFactu(unittest.TestCase):
    def test_huellas_ejemplos_oficiales_aeat(self):
        from agntia_gestoria.capabilities import verifactu as vf
        r1, r2, r3 = vf.ejemplo_oficial()
        self.assertEqual(r1["huella"], "3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60")
        self.assertEqual(r2["huella"], "F7B94CFD8924EDFF273501B01EE5153E4CE8F259766F88CF6ACB8935802A2B97")
        self.assertEqual(r3["huella"], "177547C0D57AC74748561D054A9CEC14B4C4EA23D1BEFD6F2E69E3A388F90C68")
        self.assertTrue(r1["es_primer_registro"])
        self.assertEqual(r1["registro"]["Encadenamiento"], {"PrimerRegistro": "S"})
        self.assertEqual(r2["registro"]["Encadenamiento"], {"RegistroAnterior": {"Huella": r1["huella"]}})
        self.assertEqual(r1["cadena_huella"],
                         "IDEmisorFactura=89890001K&NumSerieFactura=12345678/G33&FechaExpedicionFactura=01-01-2024&TipoFactura=F1&CuotaTotal=12.35&ImporteTotal=123.45&Huella=&FechaHoraHusoGenRegistro=2024-01-01T19:20:30+01:00")

    def test_cadena_valida_detecta_manipulacion_y_duplicados(self):
        from agntia_gestoria.capabilities import verifactu as vf
        registros = [
            {"nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "01-01-2024", "tipo_factura": "F1", "cuota_total": "12.35", "importe_total": "123.45", "fecha_hora_huso": "2024-01-01T19:20:30+01:00"},
            {"nif_emisor": "89890001K", "num_serie": "12345679/G34", "fecha_expedicion": "01-01-2024", "tipo_factura": "F1", "cuota_total": "12.35", "importe_total": "123.45", "fecha_hora_huso": "2024-01-01T19:20:35+01:00", "huella_anterior": "3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60"},
            {"tipo": "anulacion", "nif_emisor": "89890001K", "num_serie": "12345679/G34", "fecha_expedicion": "01-01-2024", "fecha_hora_huso": "2024-01-01T19:20:40+01:00", "huella_anterior": "F7B94CFD8924EDFF273501B01EE5153E4CE8F259766F88CF6ACB8935802A2B97"},
        ]
        ok = vf.validar_cadena({"registros": registros})
        self.assertTrue(ok["valida"], ok["incidencias"])
        self.assertEqual(ok["ultima_huella"], "177547C0D57AC74748561D054A9CEC14B4C4EA23D1BEFD6F2E69E3A388F90C68")
        roto = vf.validar_cadena({"registros": [{**registros[0], "huella": "A" * 64}]})
        self.assertFalse(roto["valida"])
        self.assertEqual(roto["incidencias"][0]["codigo"], "huella_no_coincide")
        duplicado = vf.validar_cadena({"registros": [registros[0], registros[0]]})
        self.assertFalse(duplicado["valida"])
        self.assertTrue(any(i["codigo"] in ("duplicado", "cadena_rota") for i in duplicado["incidencias"]))
        mal = vf.validar_cadena({"registros": [{"nif_emisor": "X", "num_serie": "1", "fecha_expedicion": "01-01-2024", "fecha_hora_huso": "2024-01-01T10:00:00+01:00"}]})
        self.assertFalse(mal["valida"])
        self.assertEqual(mal["incidencias"][0]["codigo"], "datos_invalidos")

    def test_qr_xml_rectificativa_anulacion_lote_y_numeracion(self):
        from agntia_gestoria.capabilities import verifactu as vf
        qr = vf.qr_url({"nif": "A39200019", "num_serie": "INV/2019/00001", "fecha": "2019-01-30", "importe": "1100", "entorno": "pruebas"})
        self.assertEqual(qr["url"], "https://prewww2.aeat.es/wlpl/TIKE-CONT/ValidarQR?nif=A39200019&numserie=INV%2F2019%2F00001&fecha=30-01-2019&importe=1100.00")
        self.assertEqual(qr["etiqueta"], "QR tributario:")
        self.assertEqual(qr["leyenda"], "VERI*FACTU")
        prod = vf.qr_url({"nif": "A39200019", "num_serie": "INV-1", "fecha": "2019-01-30", "importe": "1100", "entorno": "produccion"})
        self.assertTrue(prod["url"].startswith("https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR?"))
        with self.assertRaises(ValueError):
            vf.qr_url({"nif": "X", "num_serie": "1", "fecha": "2019-01-30", "importe": "1"})
        with self.assertRaises(ValueError):
            vf.qr_url({"nif": "A39200019", "num_serie": "1", "fecha": "2019-01-30", "importe": "-1"})
        xml = vf.xml_registro({"nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "01-01-2024", "cuota_total": "12.35", "importe_total": "123.45", "fecha_hora_huso": "2024-01-01T19:20:30+01:00"})
        self.assertFalse(xml["firmado"])
        self.assertIn("<RegistroAlta>", xml["xml"])
        self.assertIn("3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60", xml["xml"])
        rect = vf.preparar_rectificativa({"tipo_factura": "R1", "tipo_rectificativa": "I", "original": {"nif_emisor": "89890001K", "num_serie": "1", "fecha_expedicion": "01-01-2024"}, "importe_rectificacion": "10.00", "motivo": "Error en base"})
        self.assertEqual(rect["tipo_rectificativa"], "I")
        with self.assertRaises(ValueError):
            vf.preparar_rectificativa({"tipo_factura": "F1", "tipo_rectificativa": "I", "original": {}})
        reg = vf.registro_alta({"nif_emisor": "89890001K", "num_serie": "1", "fecha_expedicion": "01-01-2024", "tipo_factura": "R1", "tipo_rectificativa": "I", "facturas_rectificadas": [{"nif_emisor": "89890001K", "num_serie": "0", "fecha_expedicion": "31-12-2023"}], "cuota_total": "1.00", "importe_total": "11.00", "fecha_hora_huso": "2024-01-02T10:00:00+01:00"})
        self.assertEqual(reg["registro"]["TipoRectificativa"], "I")
        with self.assertRaises(ValueError):
            vf.registro_alta({"nif_emisor": "89890001K", "num_serie": "1", "fecha_expedicion": "01-01-2024", "tipo_factura": "F1", "cuota_total": "1", "importe_total": "2", "fecha_hora_huso": "2024-01-01T10:00:00"})
        lote = vf.construir_lote({"registros": [{"nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "01-01-2024", "cuota_total": "12.35", "importe_total": "123.45", "fecha_hora_huso": "2024-01-01T19:20:30+01:00"}, {"nif_emisor": "89890001K", "num_serie": "12345679/G34", "fecha_expedicion": "01-01-2024", "cuota_total": "12.35", "importe_total": "123.45", "fecha_hora_huso": "2024-01-01T19:20:35+01:00"}]})
        self.assertEqual(lote["resumen"]["altas"], 2)
        self.assertEqual(lote["resumen"]["primera_huella"], "3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60")
        self.assertEqual(lote["resumen"]["ultima_huella"], "F7B94CFD8924EDFF273501B01EE5153E4CE8F259766F88CF6ACB8935802A2B97")
        self.assertFalse(lote["enviado"])
        resumen = vf.resumen_lote(lote)
        self.assertEqual(resumen["importe_total_altas"], "246.90")
        sim = vf.simular_remision({"registros": [{"nif_emisor": "89890001K", "num_serie": "1", "fecha_expedicion": "01-01-2024", "cuota_total": "12.35", "importe_total": "123.45", "fecha_hora_huso": "2024-01-01T19:20:30+01:00"}]})
        self.assertTrue(sim["simulacion"])
        self.assertFalse(sim["enviado_a_aeat"])
        self.assertEqual(sim["aceptados"], 1)
        num = vf.validar_numeracion({"serie": "A", "numeros": ["A001", "A002", "A002", "A004"]})
        self.assertFalse(num["valida"])
        self.assertEqual(num["duplicados"], ["A002"])
        self.assertEqual(num["huecos"], ["A003"])


class Calculadoras(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "GESTORIA_OWNER_TOKEN": "owner-secret-token-12345",
            "GESTORIA_ACTORS_JSON": json.dumps({
                "agent-secret-token-12345": {"id": "bot", "role": "agent", "companies": ["*"]},
            }),
        })
        self.env.start()
        self.clientapp = create_app(self.tmp.name)
        self.client = TestClient(self.clientapp)
        self.owner = {"Authorization": "Bearer owner-secret-token-12345"}
        self.agent = {"Authorization": "Bearer agent-secret-token-12345"}
        r = self.client.post("/api/companies", headers=self.owner, json={
            "name": "Autonoma Ejemplo", "legal_form": "autonomo", "tax_territory": "common",
            "nif": "12345678Z", "operation_territories": ["common"],
            "facts": {"vat_status": "liable", "vat_periodicity": "quarterly", "vat_return_required": True,
                      "irpf_payment_model": "130", "has_employees": True, "withholds_professionals": True,
                      "processes_personal_data": True, "sif_in_scope": True, "corporate_taxpayer": False},
        })
        self.assertEqual(r.status_code, 200, r.text)
        self.company = r.json()
        self.cid = self.company["id"]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def run_cap(self, cap, body=None, headers=None, cid=None):
        return self.client.post(f"/api/companies/{cid or self.cid}/capabilities/{cap}/run",
                                headers=headers or self.owner, json=body or {})

    def ok(self, cap, body=None, headers=None, cid=None):
        r = self.run_cap(cap, body, headers, cid)
        self.assertEqual(r.status_code, 200, f"{cap}: {r.status_code} {r.text}")
        data = r.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["capability_id"], cap)
        self.assertEqual(data["company_id"], cid or self.cid)
        self.assertFalse(data["flags"]["invoice_issuance"])
        self.assertFalse(data["flags"]["official_filing"])
        self.assertFalse(data["flags"]["external_side_effects"])
        return data["result"]

    def test_rutas_catalogo_y_ejecucion_verifactu(self):
        l = self.client.get("/api/capabilities", headers=self.owner)
        self.assertEqual(l.status_code, 200)
        data = l.json()
        self.assertGreaterEqual(data["total"], 100)
        self.assertEqual(data["count"], data["total"])
        self.assertEqual(self.client.get("/api/capabilities?area=verifactu", headers=self.owner).json()["count"] >= 10, True)
        self.assertEqual(self.client.get("/api/capabilities?source=odoo19&requires_odoo=true", headers=self.owner).json()["count"] >= 40, True)
        self.assertEqual(self.client.get("/api/capabilities?q=verifactu", headers=self.owner).json()["count"] >= 5, True)
        one = self.client.get("/api/capabilities/gestoria.verifactu.huella_alta", headers=self.owner)
        self.assertEqual(one.status_code, 200)
        self.assertEqual(one.json()["execution"]["method"], "POST")
        self.assertFalse(one.json()["safety"]["requires_approval"])
        self.assertEqual(self.client.get("/api/capabilities/no.existe", headers=self.owner).status_code, 404)
        self.assertEqual(self.client.get("/api/capabilities").status_code, 401)
        none = self.client.post(f"/api/companies/{self.cid}/capabilities/no.existe/run", headers=self.owner, json={})
        self.assertEqual(none.status_code, 404)
        result = self.ok("gestoria.verifactu.registro_alta", {
            "nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "01-01-2024",
            "tipo_factura": "F1", "cuota_total": "12.35", "importe_total": "123.45",
            "fecha_hora_huso": "2024-01-01T19:20:30+01:00",
        })
        self.assertEqual(result["huella"], "3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60")
        ej = self.ok("gestoria.verifactu.ejemplos_oficiales")
        self.assertTrue(ej["coinciden"])
        qr = self.ok("gestoria.verifactu.qr_url", {"nif": "89890001K", "num_serie": "12345678/G33", "fecha": "01-01-2024", "importe": "123.45"})
        self.assertIn("ValidarQR?nif=89890001K&numserie=12345678%2FG33&fecha=01-01-2024&importe=123.45", qr["url"])
        cancel = self.ok("gestoria.verifactu.anulacion_preparar", {"nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "01-01-2024", "huella_anterior": "A" * 64, "fecha_hora_huso": "2024-01-02T10:00:00+01:00", "motivo": "Factura emitida por error"})
        self.assertEqual(cancel["estado"], "preparada_no_enviada")
        self.assertFalse(cancel["envio_aeat"])
        estado = self.ok("gestoria.verifactu.estado")
        self.assertIn("bloqueos", estado)
        self.assertNotIn("Falta NIF del emisor en el perfil de empresa.", estado["bloqueos"])
        checklist = self.ok("gestoria.verifactu.checklist")
        self.assertTrue(any(i["estado"] == "no_implementado" for i in checklist["checklist"]))

    def test_ejecucion_pura_no_escribe_ni_audita(self):
        with self.clientapp.state.db.connection() as c:
            def counts():
                return (c.execute("SELECT count(*) FROM objects").fetchone()[0], c.execute("SELECT count(*) FROM audit").fetchone()[0])
            before = counts()
        self.ok("gestoria.verifactu.registro_alta", {"nif_emisor": "89890001K", "num_serie": "1", "fecha_expedicion": "01-01-2024", "cuota_total": "12.35", "importe_total": "123.45", "fecha_hora_huso": "2024-01-01T19:20:30+01:00"})
        self.ok("gestoria.fiscal.iva_prorrata", {"cuotas_deducibles": "50", "cuotas_totales": "100"})
        with self.clientapp.state.db.connection() as c:
            after = (c.execute("SELECT count(*) FROM objects").fetchone()[0], c.execute("SELECT count(*) FROM audit").fetchone()[0])
        self.assertEqual(before, after)

    def test_facturacion_y_cobros(self):
        tot = self.ok("gestoria.factura.totales_borrador", {"retencion_pct": "15", "lineas": [{"descripcion": "Servicio", "cantidad": "3", "precio_unitario": "0.335", "tipo_impuesto": "21"}]})
        self.assertEqual((tot["base"], tot["impuesto"], tot["retencion"], tot["total"]), ("1.01", "0.21", "0.15", "1.07"))
        self.assertEqual(self.ok("gestoria.factura.linea", {"cantidad": "2", "precio_unitario": "100", "tipo_impuesto": "21"})["total_linea"], "242.00")
        self.assertEqual(self.ok("gestoria.factura.vencimiento", {"fecha_emision": "2027-01-01", "dias": 30})["fecha_vencimiento"], "2027-01-31")
        self.assertEqual(self.ok("gestoria.factura.interes_demora", {"principal": "1000", "dias": "365", "tipo_anual_pct": "5"})["interes"], "50.00")
        self.assertEqual(self.ok("gestoria.factura.descuento", {"base": "200", "descuento_pct": "10"})["neto"], "180.00")
        self.assertEqual(self.ok("gestoria.factura.rectificativa_calcular", {"base_original": "100", "cuota_original": "21", "base_nueva": "80", "cuota_nueva": "16.80"})["diferencia_total"], "-24.20")
        self.assertEqual(self.ok("gestoria.cobro.antiguedad", {"fecha_corte": "2026-12-26", "facturas": [{"cliente": "A", "importe": "121", "vencimiento": "2026-12-01"}]})["tramos"]["1_30"], "121.00")
        plan = self.ok("gestoria.cobro.recordatorios", {"fecha_corte": "2026-12-26", "facturas": [{"cliente": "A", "importe": "121", "vencimiento": "2026-12-01"}]})
        self.assertEqual(plan["plan"][0]["tramo"], "vencido_16_30")
        r = self.run_cap("gestoria.factura.linea", {"cantidad": "-2", "precio_unitario": "100", "tipo_impuesto": "21"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("cantidad", r.json()["detail"])
        with self.clientapp.state.db.connection() as c:
            self.assertEqual(self.clientapp.state.db.list(c, self.cid, "invoice_draft"), [])

    def test_contabilidad_laboral_legal_y_empresa(self):
        asiento = {"entry_date": "2026-12-01", "concept": "Compra", "lines": [{"account": "621", "debit": "100", "credit": "0"}, {"account": "572", "debit": "0", "credit": "100"}]}
        self.assertTrue(self.ok("gestoria.contabilidad.asiento_validar", asiento)["cuadrado"])
        r = self.run_cap("gestoria.contabilidad.asiento_validar", {**asiento, "lines": [{"account": "621", "debit": "100", "credit": "0"}, {"account": "572", "debit": "0", "credit": "90"}]})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.ok("gestoria.contabilidad.pgc_cuenta", {"cuenta": "430"})["grupo"], "Acreedores y deudores por operaciones comerciales")
        self.assertEqual(self.ok("gestoria.contabilidad.amortizacion_lineal", {"valor_adquisicion": "1200", "valor_residual": "0", "vida_util_anios": 4})["cuota_anual"], "300.00")
        cuadro = self.ok("gestoria.contabilidad.amortizacion_cuadro", {"valor_adquisicion": "1000", "valor_residual": "100", "vida_util_anios": 3, "anio_inicio": 2026})
        self.assertEqual(cuadro["cuadro"][-1]["valor_neto"], "100.00")
        self.assertEqual(cuadro["cuadro"][-1]["amortizacion_acumulada"], "900.00")
        self.assertEqual(self.ok("gestoria.contabilidad.ratio_liquidez", {"activo_corriente": "150", "pasivo_corriente": "100"})["ratio_liquidez"], "1.50")
        self.assertEqual(self.ok("gestoria.contabilidad.caja_prevision", {"saldo_inicial": "100", "entradas": ["50"], "salidas": ["30"]})["saldo_final_previsto"], "120.00")
        conc = self.ok("gestoria.contabilidad.banco_conciliar", {"movimientos_banco": [{"fecha": "2026-12-01", "importe": "100"}], "registros": [{"fecha": "2026-12-01", "importe": "100"}]})
        self.assertEqual(len(conc["emparejados"]), 1)
        clasif = self.ok("gestoria.contabilidad.gasto_clasificar", {"conceptos": [{"concepto": "Alquiler oficina", "importe": "500"}, {"concepto": "Cosa rara", "importe": "10"}]})
        self.assertEqual(clasif["propuestas"][0]["cuenta_propuesta"], "621")
        self.assertIsNone(clasif["propuestas"][1]["cuenta_propuesta"])
        self.assertEqual(self.ok("gestoria.laboral.ausencia_saldo", {"dias_permitidos": 30, "dias_disfrutados": 5})["saldo"]["remaining"], 25)
        sol = self.ok("gestoria.laboral.ausencia_solape", {"existentes": [{"starts_at": "2026-12-01T00:00:00+00:00", "ends_at": "2026-12-05T00:00:00+00:00", "state": "approved"}], "candidata": {"starts_at": "2026-12-04T00:00:00+00:00", "ends_at": "2026-12-08T00:00:00+00:00"}})
        self.assertTrue(sol["solapa"])
        turnos = {"plan": [{"employee_ref": "e1", "starts_at": "2026-12-01T08:00:00+01:00", "ends_at": "2026-12-01T16:00:00+01:00"}, {"employee_ref": "e1", "starts_at": "2026-12-01T15:00:00+01:00", "ends_at": "2026-12-01T20:00:00+01:00"}], "requerido": {"2026-12-01": 1}}
        self.assertFalse(self.ok("gestoria.laboral.turno_validar", turnos)["valido"])
        self.assertEqual(self.ok("gestoria.laboral.turno_cobertura", {"plan": [{"starts_at": "2026-12-01T08:00:00+01:00", "ends_at": "2026-12-01T16:00:00+01:00"}], "requerido": {"2026-12-01": 2}})["huecos"], ["2026-12-01"])
        fich = self.ok("gestoria.laboral.fichaje_emparejar", {"employee_ref": "e1", "fichajes": [{"at": "2026-12-01T08:00:00+01:00", "direction": "in"}, {"at": "2026-12-01T16:00:00+01:00", "direction": "out"}]})
        self.assertEqual(fich["minutos_netos"], 465)
        self.assertEqual(self.ok("gestoria.laboral.finiquito", {"salario_mensual": "1500", "dias_trabajados_mes": 15, "vacaciones_pendientes_dias": 2})["total_propuesto"], "850.00")
        self.assertTrue(self.ok("gestoria.laboral.contrato_checklist", {"tipo_contrato": "indefinido"})["listo_para_revision"])
        rgpd = self.ok("gestoria.legal.rgpd_registro", {"actividades": [{"nombre": "Clientes", "finalidad": "Facturar", "base_juridica": "Contrato", "categorias_datos": ["nombre", "nif"], "destinatarios": ["AEAT"], "plazo_conservacion": "6 anos"}]})
        self.assertTrue(rgpd["actividades"][0]["completa"])
        ret = self.ok("gestoria.legal.retencion_plan", {"documentos": [{"id": "f1", "tipo": "fiscal", "fecha": "2020-01-01"}], "fecha_corte": "2026-12-26"})
        self.assertEqual(ret["documentos"][0]["fecha_minima_conservacion"], "2024-01-01")
        self.assertTrue(ret["documentos"][0]["cumplido_a_corte"])
        self.assertEqual(self.ok("gestoria.empresa.auditoria_resumen")["cadena_valida"], True)
        self.assertEqual(self.ok("gestoria.empresa.exportar_resumen")["external_submissions"], False)
        dash = self.ok("gestoria.empresa.dashboard", {"year": 2026})
        self.assertIsInstance(dash, dict)
        ics = self.ok("gestoria.empresa.calendario_ics")
        self.assertIn("BEGIN:VCALENDAR", ics["ics"])

    def test_fiscal_sobre_datos_reales_de_la_empresa(self):
        cal = self.ok("gestoria.fiscal.calendario", {"hoy": "2026-12-26"})
        reglas = {o["rule_id"]: o for o in cal["obligations"]}
        self.assertEqual(reglas["vat-return"]["applicability"], "applies")
        self.assertEqual(reglas["sif-adaptation"]["due_date"], "2027-07-01")
        prop = self.ok("gestoria.fiscal.obligaciones_propuesta")
        self.assertTrue(prop["dry_run"])
        self.assertEqual(prop["escritos"], 0)
        with self.clientapp.state.db.connection() as c:
            self.assertEqual(self.clientapp.state.db.list(c, self.cid, "case"), [])
        resumen = self.ok("gestoria.fiscal.iva_resumen", {"year": 2026, "period": "4T"})
        self.assertEqual(resumen["registros_iva"], 0)
        self.assertEqual(self.ok("gestoria.fiscal.iva_prorrata", {"cuotas_deducibles": "75", "cuotas_totales": "100"})["porcentaje_prorrata"], "75.00")
        self.assertEqual(self.ok("gestoria.fiscal.recargo_equivalencia", {"base": "100", "tipo_iva": "21", "recargo_pct": "5.2"})["total"], "126.20")
        m111 = self.ok("gestoria.fiscal.modelo_111", {"year": 2026, "period": "1T"})
        self.assertEqual(m111["status"], "preparation_only")
        self.assertFalse(m111["filing_ready"])
        self.assertTrue(m111["blockers"])
        m200 = self.ok("gestoria.fiscal.modelo_200", {"year": 2025})
        self.assertFalse(m200["aplicable_al_perfil"])
        m100 = self.ok("gestoria.fiscal.modelo_100", {"year": 2025})
        self.assertTrue(m100["aplicable_al_perfil"])
        r303 = self.run_cap("gestoria.fiscal.motor_303", {"model": "303", "period": "1T", "confirmed_standard_scope": True})
        self.assertEqual(r303.status_code, 400)
        self.assertIn("registros", r303.json()["detail"].lower())

    def test_motor_303_130_con_registros_revisados(self):
        def upload_and_review(kind, ext, base, cuota, ret, rate):
            doc = self.client.post(f"/api/companies/{self.cid}/documents", headers=self.owner, files={"file": ("soporte.txt", b"Justificante sintetico", "text/plain")})
            self.assertEqual(doc.status_code, 200, doc.text)
            did = doc.json()["id"]
            rec = {"external_id": ext, "operation_date": "2026-02-10", "kind": kind, "description": f"{kind} sintetico", "tax_kind": "iva",
                   "base_amount": base, "tax_amount": cuota, "withholding_amount": ret, "document_ids": [did], "category": "ordinary",
                   "counterparty": "Cliente sintetico", "vat_treatment": "domestic_current", "tax_rate": rate,
                   **({"deductible_tax_amount": cuota, "deductible_irpf_amount": base} if kind == "expense" else {})}
            r = self.client.post(f"/api/companies/{self.cid}/tax-records", headers=self.owner, json=rec)
            self.assertEqual(r.status_code, 200, r.text)
            rid = r.json()["id"]
            rv = self.client.post(f"/api/companies/{self.cid}/tax-records/{rid}/review", headers=self.owner, json={"revision": 0, "notes": "Revisado en prueba"})
            self.assertEqual(rv.status_code, 200, rv.text)
        upload_and_review("income", "V-1", "1000.00", "210.00", "0", "21")
        upload_and_review("expense", "C-1", "500.00", "105.00", "0", "21")
        m303 = self.ok("gestoria.fiscal.motor_303", {"model": "303", "period": "1T", "confirmed_standard_scope": True})
        self.assertFalse(m303["persisted"])
        self.assertEqual(m303["boxes"]["27"], "210.00")
        self.assertEqual(m303["boxes"]["29"], "105.00")
        self.assertEqual(m303["result"]["amount"], "105.00")
        self.assertEqual(m303["filing_ready"], False)
        m130 = self.ok("gestoria.fiscal.motor_130", {"model": "130", "period": "1T", "confirmed_standard_scope": True, "previous_year_net_activity_income": "20000"})
        self.assertEqual(m130["boxes"]["01"], "1000.00")
        self.assertEqual(m130["boxes"]["02"], "500.00")
        self.assertEqual(m130["boxes"]["03"], "500.00")
        self.assertEqual(m130["boxes"]["04"], "100.00")
        self.assertEqual(m130["result"]["amount"], "100.00")
        self.assertEqual(self.ok("gestoria.fiscal.iva_resumen", {"year": 2026, "period": "1T"})["iva_devengado"], "210.00")
        m190 = self.ok("gestoria.fiscal.modelo_190", {"year": 2026})
        self.assertEqual(m190["model"], "190")
        m347 = self.ok("gestoria.fiscal.modelo_347", {"year": 2026})
        self.assertTrue(m347["operaciones_347"])
        self.assertEqual(m347["operaciones_347"][0]["contraparte"], "Cliente sintetico")
        self.assertFalse(m347["operaciones_347"][0]["supera_umbral_3005_06"])

    def test_aislamiento_por_empresa_y_credencial_viewer(self):
        other = self.client.post("/api/companies", headers=self.owner, json={"name": "Otra Empresa SL", "legal_form": "sl", "tax_territory": "common"}).json()
        oid = other["id"]
        viewer_token = "viewer-secret-token-12345"
        other_viewer = "other-viewer-token-123456"
        env = {"GESTORIA_ACTORS_JSON": json.dumps({
            "viewer-secret-token-12345": {"id": "viewer-a", "role": "viewer", "companies": [self.cid]},
            "other-viewer-token-123456": {"id": "viewer-b", "role": "viewer", "companies": [oid]},
        })}
        with patch.dict(os.environ, env):
            viewer_app = create_app(tempfile.mkdtemp())
            # La app usa la misma configuración de actores; se prueba el acceso cruzado sobre la app principal.
        with patch.dict(os.environ, env):
            c = TestClient(self.clientapp)
            status = c.get("/api/status", headers={"Authorization": f"Bearer {viewer_token}"})
            self.assertEqual(status.status_code, 200)
            self.assertEqual(status.json()["actor"], {"id": "viewer-a", "role": "viewer", "companies": [self.cid]})
            ok = c.post(f"/api/companies/{self.cid}/capabilities/gestoria.verifactu.qr_url/run",
                        headers={"Authorization": f"Bearer {viewer_token}"},
                        json={"nif": "89890001K", "num_serie": "1", "fecha": "2024-01-01", "importe": "10"})
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(ok.json()["company_id"], self.cid)
            denied = c.post(f"/api/companies/{self.cid}/capabilities/gestoria.verifactu.qr_url/run",
                            headers={"Authorization": f"Bearer {other_viewer}"},
                            json={"nif": "89890001K", "num_serie": "1", "fecha": "2024-01-01", "importe": "10"})
            self.assertEqual(denied.status_code, 404)
            denied_get = c.get(f"/api/companies/{self.cid}/capabilities", headers={"Authorization": f"Bearer {other_viewer}"})
            self.assertEqual(denied_get.status_code, 404)
            wrong = c.post(f"/api/companies/{self.cid}/capabilities/gestoria.verifactu.qr_url/run", json={})
            self.assertEqual(wrong.status_code, 401)
            badcompany = c.post("/api/companies/no-es-id/capabilities/gestoria.verifactu.qr_url/run", headers={"Authorization": f"Bearer {viewer_token}"}, json={})
            self.assertEqual(badcompany.status_code, 400)
            oversized = c.post(f"/api/companies/{self.cid}/capabilities/gestoria.verifactu.qr_url/run",
                               headers={"Authorization": f"Bearer {viewer_token}"}, content=b"{" + b" " * (300 * 1024) + b"}")
            self.assertEqual(oversized.status_code, 413)

    def test_odoo_falla_cerrado_sin_conexion_o_adaptador(self):
        ext = self.run_cap("odoo.sale.order.list")
        self.assertEqual(ext.status_code, 424)
        body = ext.json()
        self.assertEqual(body["code"], "capability_unavailable")
        self.assertIn("sale", body["message"])
        self.assertFalse(body["reconciliation_required"])
        read = self.run_cap("odoo.contacts.partner.list")
        self.assertEqual(read.status_code, 424)
        self.assertEqual(read.json()["code"], "disabled")
        installed = self.run_cap("odoo.installed.modules.list")
        self.assertEqual(installed.status_code, 424)
        from agntia_gestoria.integrations.migrations import migrate
        migrate(self.clientapp.state.db)
        with patch.dict(os.environ, {"ODOO_ADAPTER_ENABLED": "true"}):
            missing = self.run_cap("odoo.contacts.partner.list")
            self.assertEqual(missing.status_code, 424)
            self.assertEqual(missing.json()["code"], "not_configured")

    def test_odoo_catalogo_y_calculos_locales(self):
        mods = self.ok("odoo.modules.list", {"prefijo": "l10n_es_edi", "limite": 100})
        names = [m["name"] for m in mods["modules"]]
        self.assertIn("l10n_es_edi_verifactu", names)
        self.assertIn("l10n_es_edi_sii", names)
        self.assertIn("l10n_es_edi_tbai", names)
        self.assertIn("l10n_es_edi_facturae", names)
        info = self.ok("odoo.modules.info", {"modulo": "l10n_es_edi_verifactu"})
        self.assertEqual(info["name"], "Spain - Veri*Factu")
        self.assertIn("l10n_es", info["depends"])
        deps = self.ok("odoo.modules.depends", {"modulo": "l10n_es_edi_verifactu"})
        self.assertIn("l10n_es", deps["dependencias"])
        search = self.ok("odoo.modules.search", {"consulta": "verifactu"})
        self.assertTrue(any(m["name"] == "l10n_es_edi_verifactu" for m in search["modules"]))
        self.assertGreaterEqual(self.ok("odoo.modules.stats")["total"], 600)
        self.assertEqual(self.ok("odoo.sale.margin", {"lineas": [{"cantidad": "2", "precio_unitario": "100", "coste_unitario": "60"}]})["margen"], "80.00")
        self.assertEqual(self.ok("odoo.stock.reorder", {"stock_actual": "3", "stock_minimo": "10", "stock_maximo": "20", "multiplo_compra": "5"})["cantidad_a_pedir"], "20.00")
        self.assertEqual(self.ok("odoo.mrp.coste", {"componentes": [{"cantidad_por_unidad": "2", "coste_unitario": "5"}], "operaciones": [{"minutos": "30", "coste_hora": "40"}]})["coste_unitario"], "30.00")
        self.assertEqual(self.ok("odoo.project.rentabilidad", {"ingresos_facturables": "1000", "horas": [{"horas": "10", "coste_hora": "30"}], "gastos": "100"})["margen"], "600.00")
        self.assertEqual(self.ok("odoo.pos.cambio", {"total": "15.50", "pagado": "20"})["cambio"], "4.50")
        self.assertEqual(self.ok("odoo.crm.pipeline", {"oportunidades": [{"importe": "1000", "probabilidad": "50"}]})["importe_ponderado"], "500.00")
        self.assertEqual(self.ok("odoo.fleet.coste_km", {"costes": {"combustible": "300", "seguro": "100"}, "km_recorridos": "1000"})["coste_por_km"], "0.4000")
        self.assertEqual(self.ok("odoo.hr.horas_extra", {"registros": [{"fecha": "2026-12-01", "horas": "10"}], "umbral_diario_horas": "8"})["total_horas_extra"], "2")
        estado = self.ok("odoo.l10n_es.verifactu_estado")
        self.assertEqual(estado["listo_para_preparar"], True)

    def test_paquetes_declarados_tienen_manifiesto_consumible_por_agente(self):
        manifest = catalog.contracts_for_agent()
        self.assertEqual(manifest["version"], catalog.CATALOG_VERSION)
        for c in manifest["capabilities"]:
            self.assertIsInstance(c["inputs"], dict)
            self.assertEqual(c["sideEffects"][0]["kind"], "read")
            self.assertEqual(c["sideEffects"][0]["target"], "agntia-gestoria")


if __name__ == "__main__":
    unittest.main()
