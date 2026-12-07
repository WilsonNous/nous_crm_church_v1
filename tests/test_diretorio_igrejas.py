import unittest
from unittest.mock import patch
from servicos import diretorio_igrejas as d
from servicos.fluxo_transicoes import obter_proximo_estado
from constantes import EstadoVisitante

class Diretorio(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(nome="Mais de Cristo Joinville", unidade="Joinville", cidade="Joinville", estado="SC", pais="Brasil"),
            dict(nome="PIO DI CRISTO MILANO", unidade="Milano", cidade="Milano", estado=None, pais="Itália"),
        ]

    def test_menu(self):
        with patch.object(d, "consultar", return_value=self.rows):
            for texto in ("7", "7️⃣", "7.", "outras igrejas"):
                self.assertIn("Joinville", d.responder(texto))
                self.assertIn("MILANO", d.responder(texto))

    def test_cidade(self):
        with patch.object(d, "consultar", return_value=self.rows):
            self.assertIn("Joinville", d.responder("Moro em Joinville. Tem alguma Mais de Cristo lá?"))
            self.assertIn("MILANO", d.responder("Milão"))
            self.assertIn("secretaria", d.responder("endereço da igreja em Joinville"))

    def test_opcoes_existentes(self):
        with patch.object(d, "consultar") as consulta:
            for n in range(1, 7):
                self.assertIsNone(d.responder(str(n)))
                self.assertIsNotNone(obter_proximo_estado(EstadoVisitante.INICIO, str(n)))
            consulta.assert_not_called()

    def test_indisponivel(self):
        with patch.object(d, "consultar", side_effect=RuntimeError):
            self.assertIn("indisponível", d.responder("7"))
            self.assertIsNone(d.responder("Joinville"))

if __name__ == "__main__":
    unittest.main()
