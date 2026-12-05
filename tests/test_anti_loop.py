import unittest
from servicos.anti_loop import avaliar, menu_externo


class AntiLoopTests(unittest.TestCase):
    def test_unimed(self):
        for texto in (
            "Me informe o seu *nome completo*. 😊",
            "Ops! *Informe seu nome completo.*",
        ):
            self.assertTrue(menu_externo(texto))
            self.assertEqual(avaliar(texto, []), "menu_externo")

    def test_humano(self):
        for texto in ("3", "Quero pedir oração", "Quais os horários dos cultos?",
                      "Meu nome completo é Maria Silva", "Quero me batizar"):
            self.assertIsNone(avaliar(texto, []))

    def test_repeticao(self):
        texto = "Mensagem automática de atendimento"
        self.assertEqual(avaliar(texto, [texto, texto]), "mensagem_repetida")
        self.assertIsNone(avaliar("3", ["3", "3"]))


if __name__ == "__main__":
    unittest.main()
