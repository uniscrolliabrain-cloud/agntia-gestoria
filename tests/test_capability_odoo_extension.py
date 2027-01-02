"""Pruebas de las 63 capacidades Odoo que requieren conexion.

Usan un proveedor Odoo sintetico que responde a search_read y server_info.
No sustituyen la prueba contra un Odoo real: acreditan el contrato de
capacidad, el ambito de empresa, el dominio restringido, el fallo cerrado y
que nunca se llama a un metodo de escritura.
"""
import copy
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

import test_odoo_adapter as fixtures
from agntia_gestoria.app import create_app
from agntia_gestoria.capabilities import catalog, odoo_extension
from agntia_gestoria.integrations.errors import IntegrationError


CUSTOM_MODULES = {
    "account_qr_code_sepa", "account_check_printing", "account_debit_note", "l10n_es", "l10n_es_pos",
    "l10n_es_edi_sii", "l10n_es_edi_tbai", "l10n_es_edi_facturae", "product",
}
ALL_MODULES = (
    {spec.module for spec in odoo_extension.SPECS.values()}
    | CUSTOM_MODULES
    | {"base", "rpc", "account", "contacts", "agntia_bridge"}
)

PREVIEW_INPUTS = {
    "odoo.account.qr.sepa.preview": {
        "iban": "ES9121000418450200051332", "bic": "CAIXESBBXXX", "beneficiario": "Empresa Fixture SL",
        "importe": "121.00", "concepto": "Factura F-2026-001",
    },
    "odoo.account.check.printing.preview": {
        "beneficiario": "Empresa Fixture SL", "importe": "121.00", "fecha": "2026-12-01", "numero_cheque": "000123",
    },
    "odoo.account.debit.note.preview": {
        "referencia_original": "F-2026-001", "motivo": "Diferencia de precio en servicio", "base": "100.00", "tipo_iva": "21",
    },
    "odoo.l10n_es.verifactu.qr.preview": {
        "nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "2024-01-01", "importe_total": "123.45",
    },
    "odoo.l10n_es.verifactu.cancel.preview": {
        "nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "2024-01-01",
        "fecha_hora_huso": "2024-01-02T10:00:00+01:00", "motivo": "Factura emitida por error",
    },
    "odoo.l10n_es.facturae.preview": {
        "emisor": {"nif": "89890001K", "nombre": "Emisor Fixture SL"},
        "receptor": {"nif": "A39200019", "nombre": "Receptor Fixture SL"},
        "serie": "A", "numero": "2026-001", "fecha": "2026-12-01", "base_imponible": "100.00", "tipo_iva": "21",
    },
}

PREVIEW_CAPS = set(PREVIEW_INPUTS)

DATE_FIELDS = {
    "date", "date_order", "date_start", "date_end", "date_from", "date_to", "start", "stop",
    "check_in", "check_out", "scheduled_date", "date_done", "request_date", "schedule_date",
    "expiration_date", "use_date", "removal_date", "alert_date", "write_date", "create_date",
    "start_datetime", "end_datetime", "deadline", "reached_date", "date_finished", "request_date_from",
    "request_date_to", "validity_date",
}
NUMERIC_FIELDS = {
    "price_subtotal", "price_total", "value", "amount", "total_amount", "price",
    "amount_total", "amount_untaxed", "amount_tax", "amount_paid",
}
FLOAT_FIELDS = {"quantity", "product_uom_qty", "unit_amount", "worked_hours", "duration", "duration_expected", "odometer", "reserved_quantity", "number_of_days"}
RELATIONAL_FIELDS = {
    "partner_id", "user_id", "author_id", "subtype_id", "product_id", "product_tmpl_id", "company_id",
    "journal_id", "move_id", "project_id", "task_id", "so_line", "employee_id", "holiday_status_id",
    "stage_id", "team_id", "equipment_id", "vehicle_id", "service_type_id", "production_id",
    "workcenter_id", "config_id", "session_id", "event_id", "survey_id", "pricelist_id", "categ_id",
    "model_id", "state_id", "driver_id", "location_id", "lot_id", "picking_type_id", "website_id",
    "sale_order_id", "work_entry_type_id", "move_id", "partner_ids", "member_ids", "user_ids",
    "l10n_es_simplified_invoice_journal_id", "simplified_partner_id",
}


class ExtensionProvider(fixtures.Provider):
    def __init__(self):
        super().__init__()
        self.info["modules"] = {name: "19.0" for name in ALL_MODULES}
        self.unsupported = set()
        self._next_id = 1

    def call(self, model, method, payload=None):
        if method == "search_read" and model in self.unsupported:
            self.calls.append((model, method, copy.deepcopy(payload or {})))
            raise IntegrationError("unsupported", "Capacidad Odoo no disponible", 424)
        if method == "search_read":
            payload = payload or {}
            self.calls.append((model, method, copy.deepcopy(payload)))
            row = {"id": self._next_id}
            self._next_id += 1
            for field in payload.get("fields", []):
                if field == "id":
                    continue
                if field == "company_id":
                    row[field] = [1, "Empresa Fixture"]
                elif field == "company_ids":
                    row[field] = [1]
                elif field in ("partner_ids", "member_ids", "user_ids"):
                    row[field] = [1]
                elif field in NUMERIC_FIELDS:
                    row[field] = "10.00"
                elif field in FLOAT_FIELDS:
                    row[field] = 1.0
                elif field in DATE_FIELDS:
                    row[field] = "2026-12-01 10:00:00"
                elif field in RELATIONAL_FIELDS or field.endswith("_id") or field.endswith("_ids"):
                    row[field] = [1, "Referencia"]
                elif field == "state":
                    row[field] = "draft"
                elif field in ("active", "is_reached", "is_cancel", "under_warranty", "l10n_es_edi_verifactu_required"):
                    row[field] = False
                else:
                    row[field] = "x"
            limit = payload.get("limit", 100)
            return [row] if limit else []
        return super().call(model, method, payload)


class CapabilitiesOdooExtensionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.provider = ExtensionProvider()
        self.settings = {
            "ODOO_ADAPTER_ENABLED": "true", "ODOO_TEST_MODE": "true", "ODOO_IDENTITY_MODE": "standalone",
            "ODOO_BOT_KEY": "sentinel-api-key-not-for-production",
            "ODOO_BRIDGE_SIGNING_KEY": "sentinel-signing-key-not-for-production-long",
            "ODOO_REQUIRE_SCANNER": "false",
            "ODOO_DOCUMENT_KEY": Fernet.generate_key().decode(),
            "GESTORIA_OWNER_TOKEN": "owner-fixture-token-12345",
            "GESTORIA_ACTORS_JSON": json.dumps({"agent-fixture-token-12345": {"id": "bot", "role": "agent", "companies": ["*"]}}),
        }
        self.env = patch.dict(os.environ, self.settings)
        self.env.start()
        self.app = create_app(self.tmp.name)
        self.app.state.odoo_client_factory = lambda server: self.provider
        self.client = TestClient(self.app)
        self.owner = {"Authorization": "Bearer owner-fixture-token-12345"}
        company = self.client.post("/api/companies", headers=self.owner, json={
            "name": "Fixture autonomo", "legal_form": "autonomo", "tax_territory": "common",
            "nif": "ESB00000000", "facts": {"vat_status": "liable", "vat_return_required": True, "vat_periodicity": "quarterly"},
        }).json()
        self.cid = company["id"]
        self.root = "/api/companies/" + self.cid
        self.api = self.root + "/integrations/odoo"
        self.server = {
            "base_url": "http://localhost:8069", "database": "agntia_test_a", "api_key_env": "ODOO_BOT_KEY",
            "gestoria_company_id": self.cid, "tenant_id": "standalone:" + self.cid, "odoo_company_id": 1,
            "expected_instance_id": "b" * 32, "allowed_networks": ["127.0.0.0/8"],
            "allow_insecure_test": True, "write_enabled": True,
        }
        os.environ["ODOO_SERVERS_JSON"] = json.dumps({"fixture": self.server})
        created = self.client.post(self.api + "/connections", headers=self.owner, json={"server_ref": "fixture"})
        self.assertEqual(created.status_code, 200, created.text)
        validated = self.client.post(self.api + "/connections/validate", headers=self.owner, json={"revision": 0})
        self.assertEqual(validated.status_code, 200, validated.text)

    def tearDown(self):
        self.client.close()
        self.env.stop()
        self.tmp.cleanup()

    def run_cap(self, cap, body=None):
        return self.client.post(f"{self.root}/capabilities/{cap}/run", headers=self.owner, json=body or {})

    def test_las_63_capacidades_odoo_responden_sin_escribir(self):
        odoo_caps = sorted(c["id"] for c in catalog.capabilities() if c["requires_odoo"])
        self.assertEqual(len(odoo_caps), 63)
        for cap in odoo_caps:
            r = self.run_cap(cap, PREVIEW_INPUTS.get(cap))
            self.assertEqual(r.status_code, 200, f"{cap}: {r.status_code} {r.text}")
            data = r.json()
            self.assertEqual(data["status"], "ok", cap)
            self.assertEqual(data["capability_id"], cap)
            self.assertEqual(data["company_id"], self.cid)
            for flag in ("official_filing", "invoice_issuance", "journal_posting", "firmado", "external_side_effects", "persisted"):
                self.assertFalse(data["flags"][flag], f"{cap}: flag {flag}")
            result = data["result"]
            self.assertIsInstance(result, dict, cap)
            if cap in PREVIEW_CAPS:
                for flag in ("enviado", "firmado", "impreso", "emitida", "emitido", "envio_aeat", "presentado", "generado"):
                    if flag in result:
                        self.assertFalse(result[flag], f"{cap}: {flag}")
            elif cap in odoo_extension.CUSTOM_HANDLERS:
                self.assertTrue(result, cap)
            elif cap == "odoo.installed.modules.list":
                self.assertIn("modulos_instalados", result)
                self.assertEqual(result["total"], len(result["modulos_instalados"]))
            else:
                self.assertIn("registros", result, cap)
                self.assertEqual(result["total_devuelto"], len(result["registros"]), cap)
                if cap in odoo_extension.registered_ids():
                    self.assertTrue(result["solo_lectura"], cap)
        self.assertEqual(self.provider.writes, 0)

    def test_solo_se_llama_a_search_read_o_server_info(self):
        methods = set()
        payloads = []
        for cap in sorted(catalog.capabilities(), key=lambda c: c["id"]):
            if not cap["requires_odoo"]:
                continue
            r = self.run_cap(cap["id"], PREVIEW_INPUTS.get(cap["id"]))
            self.assertEqual(r.status_code, 200, f"{cap['id']}: {r.text}")
        for model, method, payload in self.provider.calls:
            methods.add(method)
            payloads.append((model, method, payload))
        self.assertLessEqual(methods, {"search_read", "server_info", "fields_get"})
        for model, method, payload in payloads:
            if method == "search_read":
                self.assertNotIn("write", payload)
                self.assertNotIn("unlink", payload)
                self.assertEqual(set(payload) - {"domain", "fields", "limit", "order"}, set())

    def test_lecturas_aplican_ambito_de_empresa_y_campos_fijos(self):
        self.provider.calls.clear()
        r = self.run_cap("odoo.sale.order.list")
        self.assertEqual(r.status_code, 200, r.text)
        call = next(p for m, method, p in self.provider.calls if m == "sale.order" and method == "search_read")
        self.assertIn(["company_id", "=", 1], call["domain"])
        self.assertEqual(call["limit"], 50)
        self.assertIn("amount_total", call["fields"])
        self.assertNotIn("*", call["fields"])

        self.provider.calls.clear()
        r = self.run_cap("odoo.l10n_es.chart.list")
        self.assertEqual(r.status_code, 200, r.text)
        acc = next(p for m, method, p in self.provider.calls if m == "account.account")
        tax = next(p for m, method, p in self.provider.calls if m == "account.tax")
        self.assertIn(["company_ids", "in", [1]], acc["domain"])
        self.assertIn(["company_id", "=", 1], tax["domain"])

        self.provider.calls.clear()
        r = self.run_cap("odoo.hr.attendance.list")
        self.assertEqual(r.status_code, 200, r.text)
        att = next(p for m, method, p in self.provider.calls if m == "hr.attendance")
        self.assertIn(["employee_id.company_id", "=", 1], att["domain"])

        self.provider.calls.clear()
        r = self.run_cap("odoo.mail.message.list")
        self.assertEqual(r.status_code, 200, r.text)
        msg = next(p for m, method, p in self.provider.calls if m == "mail.message")
        self.assertIn(["record_company_id", "=", 1], msg["domain"])

    def test_dominio_restringido_y_limites(self):
        r = self.run_cap("odoo.sale.order.list", {"dominio": [["state", "=", "sale"]], "limite": 3})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.run_cap("odoo.sale.order.list", {"dominio": [["password", "=", "x"]]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("no permitido", r.json()["detail"])
        r = self.run_cap("odoo.sale.order.list", {"dominio": [["state", "like", "sale"]]})
        self.assertEqual(r.status_code, 400)
        r = self.run_cap("odoo.sale.order.list", {"limite": 0})
        self.assertEqual(r.status_code, 400)
        r = self.run_cap("odoo.sale.order.list", {"limite": 201})
        self.assertEqual(r.status_code, 400)
        r = self.run_cap("odoo.sale.order.list", {"dominio": [["state", "=", "sale"]] * 21})
        self.assertEqual(r.status_code, 400)
        self.provider.calls.clear()
        self.run_cap("odoo.sale.order.list", {"dominio": [["password", "=", "x"]]})
        self.assertEqual(self.provider.calls, [])

    def test_modulo_ausente_falla_cerrado(self):
        self.provider.info["modules"].pop("sale")
        validated = self.client.post(self.api + "/connections/validate", headers=self.owner, json={"revision": 1})
        self.assertEqual(validated.status_code, 200, validated.text)
        r = self.run_cap("odoo.sale.order.list")
        self.assertEqual(r.status_code, 424, r.text)
        body = r.json()
        self.assertEqual(body["code"], "capability_unavailable")
        self.assertIn("sale", body["message"])

    def test_modelo_no_disponible_falla_cerrado(self):
        self.provider.unsupported.add("sale.order")
        r = self.run_cap("odoo.sale.order.list")
        self.assertEqual(r.status_code, 424, r.text)
        body = r.json()
        self.assertEqual(body["code"], "capability_unavailable")
        self.assertIn("sale.order", body["message"])

    def test_previews_no_llaman_a_search_read_y_validan_entrada(self):
        self.provider.calls.clear()
        for cap, body in PREVIEW_INPUTS.items():
            r = self.run_cap(cap, body)
            self.assertEqual(r.status_code, 200, f"{cap}: {r.text}")
        self.assertEqual(self.provider.calls, [])
        bad = self.run_cap("odoo.account.qr.sepa.preview", {**PREVIEW_INPUTS["odoo.account.qr.sepa.preview"], "iban": "ES001234"})
        self.assertEqual(bad.status_code, 400)
        bad = self.run_cap("odoo.account.debit.note.preview", {**PREVIEW_INPUTS["odoo.account.debit.note.preview"], "base": "0"})
        self.assertEqual(bad.status_code, 400)
        bad = self.run_cap("odoo.l10n_es.facturae.preview", {"emisor": {}, "receptor": {}})
        self.assertEqual(bad.status_code, 400)
        r = self.run_cap("odoo.l10n_es.facturae.preview", PREVIEW_INPUTS["odoo.l10n_es.facturae.preview"])
        result = r.json()["result"]
        self.assertIn("<Facturae", result["xml"])
        self.assertFalse(result["firmado"])
        self.assertFalse(result["presentado"])
        qr = self.run_cap("odoo.l10n_es.verifactu.qr.preview", PREVIEW_INPUTS["odoo.l10n_es.verifactu.qr.preview"]).json()["result"]
        self.assertIn("ValidarQR?", qr["url"])
        self.assertFalse(qr["envio_aeat"])

    def test_sin_adaptador_activo_falla_cerrado(self):
        with patch.dict(os.environ, {"ODOO_ADAPTER_ENABLED": "false"}):
            r = self.run_cap("odoo.sale.order.list")
            self.assertEqual(r.status_code, 424)
            self.assertEqual(r.json()["code"], "disabled")

    def test_registro_de_extensiones_coincide_con_catalogo(self):
        ids = {c["id"] for c in catalog.capabilities() if c["requires_odoo"]}
        self.assertEqual(len(ids), 63)
        registered = odoo_extension.registered_ids()
        self.assertEqual(len(registered), 55)
        self.assertTrue(registered < ids)
        self.assertEqual(len(odoo_extension.SPECS), 44)
        self.assertEqual(len(odoo_extension.CUSTOM_HANDLERS), 11)
        self.assertEqual(registered, set(odoo_extension.SPECS) | set(odoo_extension.CUSTOM_HANDLERS))
        self.assertEqual(odoo_extension.CUSTOM, set(odoo_extension.CUSTOM_HANDLERS))


if __name__ == "__main__":
    unittest.main()
