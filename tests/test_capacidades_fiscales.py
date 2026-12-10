import unittest
from datetime import date
from decimal import Decimal
from agntia_gestoria.capabilities.registros import crear_registro
from agntia_gestoria.capabilities.alertas import alertas_obligaciones
from agntia_gestoria.capabilities.audit import audit_completitud


class TestCapacidadesFiscales(unittest.TestCase):
    def test_crear_registro_iva(self):
        r = crear_registro(
            company_id="c1",
            kind="income",
            operation_date="2026-03-15",
            base_amount="1000",
            description="Servicio",
            tax_rate="21",
        )
        self.assertEqual(r.tax_amount, Decimal("210.00"))
        self.assertEqual(r.status, "draft")

    def test_alertas(self):
        hoy = date(2026, 4, 1)
        alerts = alertas_obligaciones(hoy, dias_aviso=30)
        modelos = {a["modelo"] for a in alerts}
        self.assertIn("303", modelos)
        self.assertIn("130", modelos)

    def test_audit_completitud(self):
        r1 = crear_registro("c1", "income", "2026-03-10", 100, "A")
        r1.status = "reviewed"
        r1.document_ids = ["doc1"]
        r2 = crear_registro("c1", "expense", "2026-03-20", 50, "B")  # draft, no doc
        result = audit_completitud([r1, r2], date(2026, 3, 1), date(2026, 3, 31))
        self.assertEqual(result["total_registros"], 2)
        self.assertFalse(result["listo_para_calculo"])
        self.assertIn(r2.id, result["sin_revisar"])
        self.assertIn(r2.id, result["sin_documento"])


if __name__ == "__main__":
    unittest.main()
