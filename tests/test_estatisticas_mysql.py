"""Regression for the complete statistics endpoint under strict MySQL."""
import os
import unittest
from contextlib import closing
from unittest.mock import patch
import pymysql
from flask import Flask
from routes import estatisticas

@unittest.skipUnless(os.getenv("CRM_TEST_MYSQL") == "1", "Disposable MySQL required")
class StatisticsIntegration(unittest.TestCase):
    def connect(self):
        conn = pymysql.connect(host="127.0.0.1", port=3306, user="root",
            password="ci-only-password", database="crm_test",
            cursorclass=pymysql.cursors.DictCursor, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SET SESSION sql_mode = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'")
        return conn

    def setUp(self):
        with closing(self.connect()) as conn:
            with conn.cursor() as cur:
                for table in ("status", "conversas", "visitantes", "fases", "membros"):
                    cur.execute("DROP TABLE IF EXISTS " + table)
                cur.execute("""CREATE TABLE visitantes (
                    id INT PRIMARY KEY, data_cadastro DATETIME, genero VARCHAR(32),
                    pedido_oracao TEXT, membro VARCHAR(32), indicacao VARCHAR(80),
                    origem VARCHAR(80), cidade VARCHAR(80), estado_civil VARCHAR(80),
                    data_nascimento DATE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
                cur.execute("CREATE TABLE fases (id INT PRIMARY KEY, descricao VARCHAR(64))")
                cur.execute("CREATE TABLE status (id INT PRIMARY KEY, visitante_id INT, fase_id INT, data_atualizacao DATETIME)")
                cur.execute("CREATE TABLE conversas (id INT PRIMARY KEY, visitante_id INT, tipo VARCHAR(32), data_hora DATETIME)")
                cur.execute("CREATE TABLE membros (id INT PRIMARY KEY, genero VARCHAR(32))")
                cur.executemany("""INSERT INTO visitantes
                    (id,data_cadastro,indicacao,origem,cidade,estado_civil)
                    VALUES (%s,NOW(),%s,%s,%s,%s)""",
                    [(1,"Amigo","a"," Florianópolis ","Casado"),
                     (2," Amigo ","b","Florianópolis"," Casado "),
                     (3,None,"a",None,None),(4,"","b","","")])
            conn.commit()
        self.app = Flask(__name__)
        estatisticas.register(self.app)

    def test_report_normalized_groups(self):
        with patch.object(estatisticas, "get_db_connection", self.connect):
            for period in (0, 6):
                with self.subTest(period=period):
                    response = self.app.test_client().get("/api/estatisticas/geral?meses=" + str(period))
                    self.assertEqual(response.status_code, 200, response.get_json())
                    v = response.get_json()["visitantes"]
                    self.assertEqual(v["total"], 4)
                    self.assertEqual({x["origem"]: x["total"] for x in v["origem"]},
                        {"Amigo":2,"Não informado":2})
                    self.assertEqual({x["cidade"]: x["total"] for x in v["demografia"]["cidades"]},
                        {"Florianópolis":2,"Não informada":2})
                    self.assertEqual({x["estado_civil"]: x["total"] for x in v["demografia"]["estado_civil"]},
                        {"Casado":2,"Não informado":2})
