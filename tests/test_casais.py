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

    def test_private_calendar(self):
        from datetime import date
        with self.client.session_transaction() as session:
            session["crm_admin_authenticated"]=True
        conn=MagicMock()
        conn.cursor.return_value.__enter__.return_value.fetchall.return_value=[
            dict(id=1,nome_1="Pessoa Um",nome_2="Pessoa Dois",telefone_1="48999999999",
            telefone_2=None,nascimento_1=date(1980,1,1),nascimento_2=None,
            casamento=date(2020,1,1),status="pendente")]
        with patch.object(casais,"get_db_connection",return_value=conn):
            response=self.client.get("/app/casais?periodo=mes")
            self.assertEqual(response.status_code,200)
            self.assertIn("Central de Aniversariantes",response.get_data(as_text=True))
            self.assertIn("Pessoa Um",response.get_data(as_text=True))
            self.assertEqual(response.headers["Cache-Control"],"no-store")
        self.assertNotIn("Pessoa Um",self.client.get("/casais").get_data(as_text=True))

    def test_card_center_without_couples(self):
        with self.client.session_transaction() as session:
            session["crm_admin_authenticated"]=True
        conn=MagicMock()
        conn.cursor.return_value.__enter__.return_value.fetchall.return_value=[]
        with patch.object(casais,"get_db_connection",return_value=conn):
            response=self.client.get("/app/casais")
            self.assertEqual(response.status_code,200)
            html=response.get_data(as_text=True)
            self.assertIn('id="editor-cartao"',html)
            self.assertNotIn('id="editor-cartao" hidden',html)
            self.assertIn("Criação manual",html)
            for height in (1080,1350,1920):
                self.assertIn('value="%s"' % height,html)
        self.assertNotIn('id="editor-cartao"',self.client.get("/casais").get_data(as_text=True))

class AnniversaryTest(unittest.TestCase):
    def test_dates(self):
        from datetime import date
        from servicos.casais_aniversarios import ocorrencia, anos_completos, janela, aniversarios
        self.assertEqual(ocorrencia(date(2020,2,29),2027),date(2027,2,28))
        self.assertEqual(ocorrencia(date(2020,2,29),2028),date(2028,2,29))
        self.assertEqual(anos_completos(date(2000,12,20),date(2026,12,19)),25)
        self.assertEqual(janela(date(2026,12,30),"7dias"),(date(2026,12,30),date(2027,1,5)))
        self.assertEqual(janela(date(2026,12,30),"proximo"),(date(2027,1,1),date(2027,1,31)))
        c=dict(id=1,nome_1="A",nome_2="B",casamento=date(2002,1,1),
            nascimento_1=date(1980,12,31),nascimento_2=None,status="pendente")
        e=aniversarios([c],date(2026,12,30),date(2027,1,5))
        self.assertEqual([x["tipo"] for x in e],["pessoal","casamento"])
        self.assertEqual(e[1]["bodas"],"Prata")
        self.assertEqual(e[1]["anos"],25)
        self.assertEqual(aniversarios([c],date(2002,1,1),date(2002,1,1)),[])
