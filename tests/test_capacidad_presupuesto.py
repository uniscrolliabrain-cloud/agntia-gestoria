import unittest
from agntia_gestoria.capabilities.presupuesto import (
    crear_presupuesto,
    factura_draft_from_presupuesto,
    Presupuesto,
)


class TestCapacidadPresupuesto(unittest.TestCase):
    def test_crear_presupuesto_determinista(self):
        p = crear_presupuesto(
            cliente="Cliente Test",
            lineas=[
                {"descripcion": "Servicio A", "cantidad": 2, "precio_unitario": 100.0},
                {"descripcion": "Servicio B", "cantidad": 1, "precio_unitario": 50.0},
            ],
        )
        self.assertEqual(p.estado, "draft")
        self.assertEqual(p.total, 250.0)
        self.assertEqual(p.cliente, "Cliente Test")

    def test_factura_requiere_estado_correcto(self):
        p = crear_presupuesto("Cliente", [{"descripcion": "X", "cantidad": 1, "precio_unitario": 10}])
        with self.assertRaises(ValueError):
            factura_draft_from_presupuesto(p)  # todavía draft

        p.estado = "approved"
        f = factura_draft_from_presupuesto(p)
        self.assertEqual(f.estado, "draft")
        self.assertEqual(f.total, 10.0)
        self.assertEqual(f.presupuesto_id, p.id)


if __name__ == "__main__":
    unittest.main()
