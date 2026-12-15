import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch
from flask import Flask
from routes import casais, casais_eventos as ev

class EventsTest(unittest.TestCase):
    def setUp(self):
        casais._tentativas.clear()
        self.app=Flask(__name__,template_folder="../templates")
        self.app.secret_key="test-only"
        self.app.register_blueprint(ev.bp)
        self.client=self.app.test_client()
        self.payload=dict(evento_id=1,nome_1="Pessoa Um",nome_2="Pessoa Dois",
            telefone="48999999999",consentimento=True)
        self.event=dict(id=1,capacidade=1,publicado=1,inicio=datetime(2099,1,1))
    def test_admin_guard_and_csrf(self):
        self.assertEqual(self.client.get("/app/casais/eventos").status_code,403)
        self.assertEqual(self.client.post("/app/casais/eventos/criar").status_code,403)
        with self.client.session_transaction() as s:
            s["crm_admin_authenticated"]=True
            s["casais_eventos_csrf"]="test"
        self.assertEqual(self.client.post("/app/casais/eventos/criar",data={"csrf":"wrong"}).status_code,403)
    def test_public_empty(self):
        with patch.object(ev,"listar",return_value=[]):
            self.assertEqual(self.client.get("/casais/eventos").status_code,200)
    def test_registration(self):
        for existing,count,code in [(None,0,202),(None,1,409),({"id":2},0,202)]:
            with self.subTest(existing=existing,count=count):
                conn=MagicMock()
                cur=conn.cursor.return_value.__enter__.return_value
                cur.fetchone.side_effect=[self.event,existing,{"total":count}]
                with patch.object(ev,"get_db_connection",return_value=conn):
                    res=self.client.post("/api/public/casais/eventos/inscrever",json=self.payload)
                self.assertEqual(res.status_code,code)
                self.assertIn("FOR UPDATE",cur.execute.call_args_list[0].args[0])
                self.assertEqual(conn.commit.call_count,int(existing is None and count==0))
    def test_unpublished(self):
        conn=MagicMock()
        conn.cursor.return_value.__enter__.return_value.fetchone.return_value=dict(self.event,publicado=0)
        with patch.object(ev,"get_db_connection",return_value=conn):
            self.assertEqual(self.client.post("/api/public/casais/eventos/inscrever",json=self.payload).status_code,409)
        conn.commit.assert_not_called()
