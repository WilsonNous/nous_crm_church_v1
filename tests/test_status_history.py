import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import Mock
import pymysql
import database
from servicos import fila_mensagens as fila

class StatusUnit(unittest.TestCase):
    def test_same_phase_no_insert(self):
        cur = Mock()
        cur.fetchone.side_effect = [{"id": 1}, {"fase_id": 4}]
        database._registrar_fase(cur, 1, 4, "test")
        self.assertEqual(cur.execute.call_count, 2)

    def test_transition_inserts(self):
        cur = Mock()
        cur.fetchone.side_effect = [{"id": 1}, {"fase_id": 4}]
        database._registrar_fase(cur, 1, 5, "test")
        self.assertIn("INSERT INTO status", cur.execute.call_args.args[0])

    def test_welcome_eligibility(self):
        cur = Mock()
        valid = {"id_legado": None, "tem_status": 0, "tem_conversa": 0}
        for rows, expected in [([valid], True), ([], False),
            ([valid, valid], False), ([dict(valid, id_legado=42)], False),
            ([dict(valid, tem_status=1)], False), ([dict(valid, tem_conversa=1)], False)]:
            cur.fetchall.return_value = rows
            self.assertEqual(fila._boas_vindas_elegivel(cur, "5548999999999"), expected)

@unittest.skipUnless(os.getenv("CRM_TEST_MYSQL") == "1", "MySQL descartavel requerido")
class StatusIntegration(unittest.TestCase):
    def connect(self):
        return pymysql.connect(host="127.0.0.1", port=3306, user="root",
            password="ci-only-password", database="crm_test",
            cursorclass=pymysql.cursors.DictCursor, autocommit=False)

    def setUp(self):
        with closing(self.connect()) as conn:
            with conn.cursor() as cur:
                for table in ("status", "conversas", "visitantes"):
                    cur.execute("DROP TABLE IF EXISTS " + table)
                cur.execute("CREATE TABLE visitantes (id INT PRIMARY KEY, telefone VARCHAR(32), id_legado BIGINT) ENGINE=InnoDB")
                cur.execute("CREATE TABLE conversas (id INT AUTO_INCREMENT PRIMARY KEY, visitante_id INT) ENGINE=InnoDB")
                cur.execute("""CREATE TABLE status (id INT AUTO_INCREMENT PRIMARY KEY,
                    visitante_id INT, fase_id INT, data_atualizacao DATETIME, origem VARCHAR(255),
                    INDEX ix_status (visitante_id,data_atualizacao,id)) ENGINE=InnoDB""")
                cur.executemany("INSERT INTO visitantes VALUES (%s,%s,%s)",
                    [(1,"48999999999",42),(2,"48988888888",None),(3,"48977777777",None)])
                cur.execute("INSERT INTO status (visitante_id,fase_id,data_atualizacao,origem) VALUES (1,4,'2026-01-01','atual'),(1,5,'2025-01-01','legado'),(1,6,'2026-01-01','empate')")
            conn.commit()

    def test_history_and_concurrency(self):
        def transition(_):
            with closing(self.connect()) as conn:
                with conn.cursor() as cur:
                    database._registrar_fase(cur,1,7,"test")
                conn.commit()
        with closing(self.connect()) as conn:
            with conn.cursor() as cur:
                database._registrar_fase(cur,1,6,"test")
            conn.commit()
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(transition,range(8)))
        with closing(self.connect()) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT fase_id,origem FROM status WHERE visitante_id=1 ORDER BY id")
                self.assertEqual([(r["fase_id"],r["origem"]) for r in cur.fetchall()],
                    [(4,"atual"),(5,"legado"),(6,"empate"),(7,"test")])

    def test_eligibility_real_mysql(self):
        with closing(self.connect()) as conn:
            with conn.cursor() as cur:
                self.assertFalse(fila._boas_vindas_elegivel(cur,"5548999999999"))
                self.assertTrue(fila._boas_vindas_elegivel(cur,"5548988888888"))
                cur.execute("INSERT INTO conversas (visitante_id) VALUES (3)")
                self.assertFalse(fila._boas_vindas_elegivel(cur,"5548977777777"))
            conn.rollback()
