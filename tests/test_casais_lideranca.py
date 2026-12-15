import unittest
import time
from unittest.mock import patch, MagicMock
from flask import Flask
from werkzeug.security import generate_password_hash
from routes import casais, casais_eventos, casais_lideranca as lider
from servicos.casais_acesso import acesso_casais

class LeadershipTest(unittest.TestCase):
    def setUp(self):
        self.app=Flask(__name__,template_folder="../templates")
        self.app.secret_key="test-only"
        for bp in (casais.casais_bp,casais_eventos.bp,lider.bp):
            self.app.register_blueprint(bp)
        self.client=self.app.test_client()
        self.config=patch.dict("os.environ",{"CASAIS_USER":"test-lider","CASAIS_PASSWORD_HASH":generate_password_hash("test-only-password",method="pbkdf2:sha256:1000")})
        self.config.start()
        self.addCleanup(self.config.stop)
        lider._tentativas.clear()
    def login(self):
        self.assertEqual(self.client.get("/casais/login").status_code,200)
        with self.client.session_transaction() as s:
            csrf=s["casais_lider_csrf"]
        return self.client.post("/casais/login",data={"csrf":csrf,"usuario":"test-lider","senha":"test-only-password"})
    def test_login_scope_expiry_and_logout(self):
        self.assertEqual(self.client.get("/app/casais/relatorios").status_code,403)
        self.assertEqual(self.client.get("/app/casais/notificacoes").status_code,403)
        self.assertEqual(self.client.post("/casais/login",data={}).status_code,403)
        self.assertEqual(self.login().status_code,303)
        with self.client.session_transaction() as s:
            self.assertNotIn("crm_admin_authenticated",s)
            self.assertNotIn("crm_admin_username",s)
            self.assertGreater(s["casais_expira"],time.time())
        with patch.object(casais_eventos,"listar",return_value=[]):
            self.assertEqual(self.client.get("/app/casais/eventos").status_code,200)
        with self.client.session_transaction() as s:
            s["casais_expira"]=time.time()-1
        self.assertEqual(self.client.get("/app/casais/relatorios").status_code,403)
        self.assertEqual(self.login().status_code,303)
        with self.client.session_transaction() as s:
            s["casais_lider_csrf"]="logout-test"
        self.assertEqual(self.client.post("/app/casais/sair",data={"csrf":"bad"}).status_code,403)
        self.assertEqual(self.client.post("/app/casais/sair",data={"csrf":"logout-test"}).status_code,303)
        self.assertEqual(self.client.get("/app/casais/notificacoes").status_code,403)
    def test_reports_and_notifications(self):
        self.assertEqual(self.login().status_code,303)
        conn=MagicMock()
        cur=conn.cursor.return_value.__enter__.return_value
        cur.fetchone.side_effect=[{"total":12},{"total":4}]
        cur.fetchall.return_value=[]
        with patch.object(lider,"get_db_connection",return_value=conn):
            r=self.client.get("/app/casais/relatorios?ano=2026")
            self.assertEqual(r.status_code,200)
            self.assertIn("Relatório de 2026",r.get_data(as_text=True))
            self.assertEqual(self.client.get("/app/casais/relatorios?ano=abc").status_code,400)
            n=self.client.get("/app/casais/notificacoes")
            self.assertEqual(n.status_code,200)
            self.assertIn("Nenhuma mensagem é enviada automaticamente",n.get_data(as_text=True))
            self.assertEqual(n.headers["Cache-Control"],"no-store")
    def test_credential_rotation_revokes_session(self):
        self.assertEqual(self.login().status_code,303)
        with patch.dict("os.environ",{"CASAIS_PASSWORD_HASH":"changed"}):
            self.assertEqual(self.client.get("/app/casais/notificacoes").status_code,403)
