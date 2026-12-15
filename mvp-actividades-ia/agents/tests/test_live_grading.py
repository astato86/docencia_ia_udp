"""Comprobación optativa con una entrega sintética; consume créditos de OpenRouter."""
import os
import unittest

from activities.grading_agent import correct
from tests.test_grading import pdf
from tests.test_live_agents import load_env_local


@unittest.skipUnless(os.getenv("RUN_LIVE_AGENT_TESTS") == "1", "Prueba con proveedor externo")
class LiveGradingTest(unittest.TestCase):
    def test_correct_answer(self):
        load_env_local()
        document = {
            "entregable": {"secciones": [{"contenido": "Calcula 15 + 27 y explica el cálculo.",
                                          "pauta": "42. Sumar 15 y 20, y luego sumar 7."}]},
            "rubrica": {"escala": "nota", "exigencia": 60, "puntajeTotal": 10,
                        "niveles": [{"id": "N1", "nombre": "Logrado", "porcentaje": 100},
                                    {"id": "N2", "nombre": "Incorrecto", "porcentaje": 0}],
                        "criterios": [{"id": "c1", "nombre": "Suma", "puntaje": 10,
                                       "descriptores": {"N1": "Resultado y método correctos.",
                                                        "N2": "Falta el método o hay errores."}}]},
        }
        result = correct(document, {"submission": pdf("15 + 20 = 35. Luego 35 + 7 = 42.")}, lambda: None)
        self.assertEqual(result["resultado"], 7)
        self.assertEqual(result["criterios"][0]["nivel"], "Logrado")
