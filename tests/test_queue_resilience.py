import os
import time
import statistics
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import pymysql
from servicos import fila_mensagens as fila

@unittest.skipUnless(os.getenv("CRM_TEST_MYSQL") == "1", "MySQL descartavel requerido")
class QueueIntegration(unittest.TestCase):
    def connect(self):
        return pymysql.connect(host="127.0.0.1", port=3306, user="root",
            password="ci-only-password", database="crm_test",
            cursorclass=pymysql.cursors.DictCursor, autocommit=False)

    def setUp(self):
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DROP TABLE IF EXISTS fila_envios")
                cur.execute("""CREATE TABLE fila_envios (
                    id INT AUTO_INCREMENT PRIMARY KEY, numero VARCHAR(20),
                    mensagem TEXT, imagem_url TEXT, tentativas INT DEFAULT 0,
                    meta_json JSON, status VARCHAR(20), scheduled_for DATETIME,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    INDEX ix_claim(status, created_at, id)
                ) ENGINE=InnoDB""")
                cur.executemany("INSERT INTO fila_envios(numero,mensagem,meta_json,status) VALUES (%s,%s,%s,%s)",
                    [("5548999999999","teste",'{"origem":"boas_vindas_massa"}',"pendente")] * 100 +
                    [("5548999999999","retido",'{}',"processando")])
            conn.commit()

    def test_concurrent_claim_trial(self):
        with patch.object(fila, "get_db_connection", self.connect), patch.dict(os.environ, {"ZAPI_LICENSE_MODE":"trial"}):
            with ThreadPoolExecutor(max_workers=4) as pool:
                batches = list(pool.map(lambda _: fila._db_claim_batch(1), range(100)))
        ids = [row["id"] for batch in batches for row in batch]
        self.assertEqual(len(ids), 100)
        self.assertEqual(len(set(ids)), 100)
        self.assertNotIn(101, ids)

    def test_production_claim(self):
        with patch.object(fila, "get_db_connection", self.connect), patch.dict(os.environ, {"ZAPI_LICENSE_MODE":"production"}):
            self.assertEqual(len(fila._db_claim_batch(1)), 1)

    def test_claim_benchmark(self):
        for workers in (1, 2, 4):
            self.setUp()
            def claim(_):
                start = time.perf_counter()
                rows = fila._db_claim_batch(1)
                return rows, time.perf_counter() - start
            start = time.perf_counter()
            with patch.object(fila, "get_db_connection", self.connect):
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    results = list(pool.map(claim, range(100)))
            elapsed = time.perf_counter() - start
            ids = [row["id"] for rows, _ in results for row in rows]
            latency = sorted(t for _, t in results)
            self.assertEqual(len(ids), 100)
            self.assertEqual(len(set(ids)), 100)
            print(f"BENCH workers={workers} claims/s={100/elapsed:.2f} "
                  f"p50_ms={statistics.median(latency)*1000:.2f} "
                  f"p95_ms={latency[94]*1000:.2f}", flush=True)
