import unittest
from unittest.mock import patch, MagicMock
from flask import Flask
from routes import casais

class CouplesTest(unittest.TestCase):
    def setUp(self):
        casais._tentativas.clear()
        self.app=Flask(__name__,template_folder="../templates")
        self.app.secret_key="test-only"
        self.app.register_blueprint(casais.casais_bp)
        self.client=self.app.test_client()
        self.payload=dict(nome_1="Pessoa Um",nome_2="Pessoa Dois",
            telefone_1="48999999999",casamento="2020-01-01",consentimento=True)
    def test_public_and_private(self):
        self.assertEqual(self.client.get("/casais").status_code,200)
        self.assertEqual(self.client.get("/app/casais").status_code,302)
        self.assertEqual(self.client.get("/api/public/casais").status_code,405)
    def test_invalid(self):
        with patch.object(casais,"get_db_connection") as db:
            for change in (dict(consentimento=False),dict(casamento="invalid"),dict(telefone_1="123")):
                self.assertEqual(self.client.post("/api/public/casais",json=dict(self.payload,**change)).status_code,400)
            db.assert_not_called()
    def test_submission(self):
        conn=MagicMock()
        with patch.object(casais,"get_db_connection",return_value=conn):
            self.assertEqual(self.client.post("/api/public/casais",json=self.payload).status_code,202)
            conn.commit.assert_called_once()
            query,params=conn.cursor.return_value.__enter__.return_value.execute.call_args.args
            self.assertIn("ON DUPLICATE KEY UPDATE id=id",query)
            self.assertEqual(params[0],"Pessoa Um")

    def test_rate_limit_and_cache(self):
        with patch.object(casais, "_LIMITE", 1), patch.object(casais, "get_db_connection") as db:
            self.assertEqual(self.client.post("/api/public/casais",json={}).status_code,400)
            self.assertEqual(self.client.post("/api/public/casais",json={}).status_code,429)
            db.assert_not_called()
        self.assertEqual(self.client.get("/casais").headers["Cache-Control"],"no-store")
