import os
import unittest
from pathlib import Path
from unittest.mock import patch
import pymysql
from servicos import diretorio_igrejas as d

@unittest.skipUnless(os.getenv("CRM_TEST_MYSQL") == "1", "MySQL descartável necessário")
class DiretorioMySQL(unittest.TestCase):
    def connect(self):
        return pymysql.connect(host="127.0.0.1", user="root", password="ci-only-password",
                               database="crm_test", charset="utf8mb4",
                               cursorclass=pymysql.cursors.DictCursor, autocommit=True)

    def seed(self, cur):
        sql = Path("sql/igrejas.sql").read_text(encoding="utf-8")
        for stmt in sql.split(";"):
            if stmt.strip():
                cur.execute(stmt)

    def test_carga_e_consulta(self):
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DROP TABLE IF EXISTS igrejas")
                self.seed(cur)
                cur.execute("SELECT pais, COUNT(*) AS n FROM igrejas GROUP BY pais")
                self.assertEqual({r["pais"]:r["n"] for r in cur.fetchall()},
                                 {"Brasil":20,"Espanha":1,"Estados Unidos":1,"Itália":1})
                cur.execute("UPDATE igrejas SET endereco='Endereço de teste', ativo=0 WHERE id=10")
                self.seed(cur)
                cur.execute("SELECT endereco,ativo FROM igrejas WHERE id=10")
                self.assertEqual(cur.fetchone(), {"endereco":"Endereço de teste","ativo":0})
        with patch.object(d, "get_db_connection", side_effect=self.connect):
            self.assertEqual(len(d.consultar()),22)
            self.assertNotIn("Joinville", d.responder("7"))
            self.assertIn("MILANO", d.responder("Milão"))
            self.assertIn("Tubarão", d.responder("Tubarao"))
            self.assertIsNone(d.responder("horários dos cultos em Canasvieiras"))
