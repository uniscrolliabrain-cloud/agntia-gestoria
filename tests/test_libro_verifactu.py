import unittest
from decimal import Decimal
from agntia_gestoria.capabilities.libro import crear_asiento
from agntia_gestoria.capabilities.verifactu import VeriFactuChain


class TestLibroYVeriFactu(unittest.TestCase):
    def test_asiento_cuadrado(self):
        a = crear_asiento(
            "c1",
            "2026-12-10",
            "Venta",
            [
                {"cuenta": "430", "debe": 121, "haber": 0},
                {"cuenta": "700", "debe": 0, "haber": 100},
                {"cuenta": "477", "debe": 0, "haber": 21},
            ],
        )
        self.assertEqual(len(a.apuntes), 3)

    def test_asiento_descuadrado_falla(self):
        with self.assertRaises(ValueError):
            crear_asiento("c1", "2026-12-10", "Mal", [{"cuenta": "430", "debe": 100}])

    def test_cadena_verifactu_independiente_por_tenant(self):
        chain = VeriFactuChain()
        r1 = chain.registrar("tenantA", "B12345678", "A-001", "2026-12-10", 100, 21, 121)
        r2 = chain.registrar("tenantA", "B12345678", "A-002", "2026-12-10", 50, 10.5, 60.5)
        rB = chain.registrar("tenantB", "X98765432", "B-001", "2026-12-10", 200, 42, 242)

        self.assertEqual(r2.huella_anterior, r1.huella)
        self.assertIsNone(rB.huella_anterior)
        self.assertEqual(len(chain.cadena("tenantA")), 2)
        self.assertEqual(len(chain.cadena("tenantB")), 1)

        # huellas distintas
        self.assertNotEqual(r1.huella, r2.huella)
        self.assertNotEqual(r1.huella, rB.huella)


if __name__ == "__main__":
    unittest.main()
