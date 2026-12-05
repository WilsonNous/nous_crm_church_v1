import unittest
from unittest.mock import patch, MagicMock
from servicos.anti_loop import avaliar, menu_externo, motivo_bloqueio, motivo_saida, lock_fallback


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

    @patch("servicos.anti_loop.get_db_connection")
    def test_suspensao(self, connect):
        cur = connect.return_value.cursor.return_value.__enter__.return_value
        cur.fetchall.return_value = [{"mensagem": "Ops! Informe seu nome completo.", "recente": 1}]
        self.assertEqual(motivo_bloqueio("48999999999", "Outra mensagem"), "suspensao_temporaria")
        cur.fetchall.return_value = []
        self.assertIsNone(motivo_bloqueio("48999999999", "Quero pedir oração"))

    @patch("servicos.anti_loop.get_db_connection")
    def test_saida(self, connect):
        cur = connect.return_value.cursor.return_value.__enter__.return_value
        cur.fetchone.return_value = {"id": 1}
        self.assertEqual(motivo_saida("5548999999999", 2, "fallback"), "anti_loop_fallback_repetido")
        cur.fetchone.return_value = None
        self.assertIsNone(motivo_saida("5548999999999", 2, "fallback"))

    @patch("servicos.anti_loop.get_db_connection", return_value=None)
    def test_banco_indisponivel(self, connect):
        self.assertEqual(motivo_bloqueio("48999999999", "Olá"), "banco_indisponivel")
        self.assertEqual(motivo_saida("5548999999999", 2, "fallback"), "anti_loop_banco_indisponivel")

    @patch("servicos.anti_loop.get_db_connection")
    def test_lock(self, connect):
        cur = connect.return_value.cursor.return_value.__enter__.return_value
        cur.fetchone.return_value = {"acquired": 1}
        with lock_fallback("5548999999999"):
            self.assertEqual(cur.execute.call_count, 1)
        self.assertEqual(cur.execute.call_count, 2)
        connect.return_value.close.assert_called_once()

    @patch("servicos.anti_loop.get_db_connection")
    def test_lock_recusado(self, connect):
        cur = connect.return_value.cursor.return_value.__enter__.return_value
        cur.fetchone.return_value = {"acquired": 0}
        with self.assertRaises(RuntimeError):
            with lock_fallback("5548999999999"):
                self.fail("Envio não pode ocorrer sem lock")

    def test_repeticao(self):
        texto = "Mensagem automática de atendimento"
        self.assertEqual(avaliar(texto, [texto, texto]), "mensagem_repetida")
        self.assertIsNone(avaliar("3", ["3", "3"]))


if __name__ == "__main__":
    unittest.main()
