import unittest
import tempfile
from pathlib import Path
from decimal import Decimal
from datetime import date

from agntia_gestoria.capabilities.store import GestoriaStore
from agntia_gestoria.capabilities.presupuesto import FacturaBorrador
from agntia_gestoria.capabilities.asiento_desde_factura import asiento_desde_factura, qr_placeholder
from agntia_gestoria.capabilities.libro import crear_asiento


class TestAsientoYStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "t.db"
        self.store = GestoriaStore(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_asiento_desde_factura_y_saldo(self):
        f = FacturaBorrador(presupuesto_id="p1", total=121.0, estado="draft")
        asiento = asiento_desde_factura("c1", f, fecha="2026-12-10")
        self.store.save_asiento(asiento)

        saldo_430 = self.store.saldo_cuenta("c1", "430")
        saldo_700 = self.store.saldo_cuenta("c1", "700")
        saldo_477 = self.store.saldo_cuenta("c1", "477")

        self.assertEqual(saldo_430, Decimal("121"))
        self.assertEqual(saldo_700, Decimal("-100"))
        self.assertEqual(saldo_477, Decimal("-21"))

    def test_qr_placeholder(self):
        qr = qr_placeholder("B12345678", "A-001", "2026-12-10", "121.00")
        self.assertTrue(len(qr) > 10)
        self.assertIsInstance(qr, str)


if __name__ == "__main__":
    unittest.main()
