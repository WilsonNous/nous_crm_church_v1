import unittest
from datetime import date
from unittest.mock import MagicMock,patch
from flask import Flask
from routes import casais
from servicos.casais_aniversarios import aniversarios

class GestaoCasaisTest(unittest.TestCase):
    def setUp(self):
        app=Flask(__name__,template_folder="../templates")
        app.secret_key="test-only"
        app.register_blueprint(casais.casais_bp)
        self.client=app.test_client()
        self.conn=MagicMock()
        self.cur=self.conn.cursor.return_value.__enter__.return_value
        self.row=dict(id=1,nome_1="José Silva",nome_2="Ana Silva",telefone_1="48999999999",
            telefone_2=None,nascimento_1=None,nascimento_2=None,casamento=date(2020,1,1),status="pendente")
        self.cur.fetchone.return_value=self.row
        self.cur.fetchall.return_value=[self.row]
        self.patch=patch.object(casais,"get_db_connection",return_value=self.conn)
        self.patch.start()
        self.addCleanup(self.patch.stop)
    def login(self):
        with self.client.session_transaction() as s:
            s["crm_admin_authenticated"]=True
            s["crm_admin_username"]="teste"
            s["casais_lider_csrf"]="valid"
    def test_access_csrf(self):
        self.assertEqual(self.client.get("/app/casais/cadastro/1").status_code,403)
        self.login()
        self.assertEqual(self.client.post("/app/casais/cadastro/1",data={"acao":"status","status":"ativo"}).status_code,403)
        self.conn.commit.assert_not_called()
    def test_validate_audit(self):
        self.login()
        res=self.client.post("/app/casais/cadastro/1",data={"csrf":"valid","acao":"status","status":"ativo"})
        self.assertEqual(res.status_code,303)
        calls=self.cur.execute.call_args_list
        self.assertIn("FOR UPDATE",calls[0].args[0])
        self.assertIn("UPDATE ministerio_casais SET status",calls[1].args[0])
        self.assertIn("ministerio_casais_historico",calls[2].args[0])
        self.assertEqual(calls[2].args[1],(1,"secretaria:teste","status","status","pendente","ativo"))
        self.conn.commit.assert_called_once()
    def test_edit_optional_birthdays(self):
        self.login()
        res=self.client.post("/app/casais/cadastro/1",data={"csrf":"valid","acao":"editar",
            "nome_1":"José Silva","nome_2":"Ana Souza","telefone_1":"(48) 99999-9999","casamento":"2020-01-01"})
        self.assertEqual(res.status_code,303)
        self.assertIn("chave_cadastro",self.cur.execute.call_args_list[1].args[0])
        self.assertEqual(self.cur.execute.call_args_list[2].args[1][3],"nome_2")
    def test_invalid_edit(self):
        self.login()
        res=self.client.post("/app/casais/cadastro/1",data={"csrf":"valid","acao":"editar","nome_1":"A"})
        self.assertEqual(res.status_code,400)
        self.conn.commit.assert_not_called()
    def test_search(self):
        self.login()
        res=self.client.get("/app/casais?q=Jose&situacao=pendente")
        self.assertEqual(res.status_code,200)
        self.assertIn("Editar / histórico",res.get_data(as_text=True))
        self.assertIn("(48) 99999-9999",res.get_data(as_text=True))
    def test_inactive_calendar(self):
        self.assertEqual(aniversarios([dict(self.row,status="inativo")],date(2026,1,1),date(2026,1,1)),[])
