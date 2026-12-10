import unittest
import tempfile
from pathlib import Path
from agntia_gestoria.capabilities.store import GestoriaStore
from agntia_gestoria.capabilities.presupuesto import crear_presupuesto, factura_draft_from_presupuesto


class TestStorePresupuesto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.db"
        self.store = GestoriaStore(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_persistencia_y_aprobacion(self):
        p = crear_presupuesto(
            "Cliente Persist",
            [{"descripcion": "Item", "cantidad": 1, "precio_unitario": 100}],
        )
        self.store.save_presupuesto(p)

        loaded = self.store.get_presupuesto(p.id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.estado, "draft")
        self.assertEqual(loaded.total, 100)

        approved = self.store.approve_presupuesto(p.id)
        self.assertEqual(approved.estado, "approved")

        factura = factura_draft_from_presupuesto(approved)
        self.store.save_factura(factura)
        # basic check that it saved (no get yet, but no exception)
        self.assertEqual(factura.total, 100)


if __name__ == "__main__":
    unittest.main()
