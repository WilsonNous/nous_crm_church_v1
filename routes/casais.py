"""Public intake and private CRM view for the couples ministry."""
import hashlib
import logging
import re
import time
from collections import deque
from threading import Lock
from contextlib import closing
from datetime import date, datetime
from zoneinfo import ZoneInfo
from servicos.casais_aniversarios import aniversarios, janela, anos_completos, BODAS
from flask import Blueprint, render_template, request, jsonify, session, redirect, abort, url_for
from database import get_db_connection
from servicos.casais_acesso import acesso_casais
from routes.casais_lideranca import csrf, verificar_csrf
from servicos.casais_acesso import lider_config

casais_bp = Blueprint("casais", __name__)
# Bounded, per-worker throttle; no trust in client-supplied forwarding headers.
_tentativas = deque()
_trava = Lock()
_LIMITE = 60
_JANELA = 60

def _admitir_cadastro():
    agora = time.monotonic()
    with _trava:
        while _tentativas and agora - _tentativas[0] >= _JANELA:
            _tentativas.popleft()
        if len(_tentativas) >= _LIMITE:
            return False
        _tentativas.append(agora)
        return True

@casais_bp.after_request
def proteger_resposta(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@casais_bp.get("/casais")
@casais_bp.get("/casais/cadastro")
def pagina_publica():
    return render_template("casais_publico.html")

def validar_dados(d):
    def nome(k):
        x = d.get(k)
        if not isinstance(x, str) or not 3 <= len(x.strip()) <= 120:
            raise ValueError()
        return " ".join(x.split())
    def tel(k, required=False):
        x = d.get(k) or ""
        if not isinstance(x, str) or len(x)>32:
            raise ValueError()
        x = re.sub(r"[^0-9]", "", x)
        if len(x) in (12,13) and x.startswith("55"):
            x=x[2:]
        if not x and not required:
            return None
        if not re.fullmatch(r"[1-9][0-9]{9,10}", x):
            raise ValueError()
        return x
    def dt(k, required=False):
        x=d.get(k)
        if not x and not required:
            return None
        if not isinstance(x,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",x):
            raise ValueError()
        parsed=date.fromisoformat(x)
        if parsed.year < 1900 or parsed > datetime.now(ZoneInfo("America/Sao_Paulo")).date():
            raise ValueError()
        return parsed
    n1,n2=nome("nome_1"),nome("nome_2")
    t1,t2=tel("telefone_1",True),tel("telefone_2")
    a1,a2=dt("nascimento_1"),dt("nascimento_2")
    casamento=dt("casamento",True)
    if any(a and a >= casamento for a in (a1,a2)):
        raise ValueError()
    return n1,n2,t1,t2,a1,a2,casamento

def chave_casal(n1,n2,casamento):
    return hashlib.sha256(("|".join(sorted([n1.casefold(),n2.casefold()]))+"|"+casamento.isoformat()).encode()).hexdigest()

def telefone_formatado(t):
    if not t: return "—"
    if re.fullmatch(r"[0-9]{10,11}",t):
        return f"({t[:2]}) {t[2:-4]}-{t[-4:]}"
    return t

@casais_bp.post("/api/public/casais")
def cadastrar():
    if not _admitir_cadastro():
        return jsonify(error="Muitas tentativas. Aguarde um minuto."), 429
    if request.content_length is None or request.content_length > 8000:
        return jsonify(error="Tamanho inválido."), 413
    if not request.is_json:
        return jsonify(error="Formato inválido."), 415
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(error="Dados inválidos."), 400
    if d.get("website"):
        return jsonify(message="Cadastro recebido."), 202
    if d.get("consentimento") is not True:
        return jsonify(error="Confirme a autorização para o cadastro."), 400
    try:
        n1,n2,t1,t2,a1,a2,casamento=validar_dados(d)
    except (ValueError,TypeError):
        return jsonify(error="Revise nomes, telefones e datas informados."),400
    # A repeated request never overwrites an existing submission.
    key=chave_casal(n1,n2,casamento)
    try:
        with closing(get_db_connection()) as conn:
            if not conn:
                return jsonify(error="Cadastro temporariamente indisponível."),503
            with conn.cursor() as cur:
                cur.execute("""INSERT INTO ministerio_casais
                    (nome_1,nome_2,telefone_1,telefone_2,nascimento_1,nascimento_2,
                     casamento,consentimento_em,chave_cadastro)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(),%s)
                    ON DUPLICATE KEY UPDATE id=id""",
                    (n1,n2,t1,t2,a1,a2,casamento,key))
            conn.commit()
        return jsonify(message="Cadastro recebido para conferência da liderança."),202
    except Exception:
        logging.error("Falha ao gravar cadastro de casal")
        return jsonify(error="Cadastro temporariamente indisponível. Tente novamente."),503

@casais_bp.get("/app/casais")
def painel():
    # The application's existing session guard protects this page.
    from flask import session, redirect
    if not acesso_casais():
        return redirect("/casais/login")
    try:
        with closing(get_db_connection()) as conn:
            if not conn:
                raise ConnectionError()
            with conn.cursor() as cur:
                cur.execute("""SELECT id,nome_1,nome_2,telefone_1,telefone_2,
                    nascimento_1,nascimento_2,casamento,status
                    FROM ministerio_casais ORDER BY MONTH(casamento),DAY(casamento),id""")
                rows=cur.fetchall()
        hoje=datetime.now(ZoneInfo("America/Sao_Paulo")).date()
        periodo=request.args.get("periodo","mes")
        if periodo not in {"hoje","7dias","mes","proximo"}:
            periodo="mes"
        inicio,fim=janela(hoje,periodo)
        # Calendar uses all records; the directory retains its existing display limit.
        eventos=aniversarios(rows,inicio,fim)
        for c in rows:
            c["anos_casamento"]=anos_completos(c["casamento"],hoje)
            c["bodas"]=BODAS.get(c["anos_casamento"])
        filtro=request.args.get("situacao","todos")
        if filtro not in {"todos","pendente","ativo","inativo"}: filtro="todos"
        busca=request.args.get("q","").strip()[:120]
        # Search applies before the display cap; calendar remains independent.
        import unicodedata
        def normal(v):
            return "".join(ch for ch in unicodedata.normalize("NFKD",v.casefold()) if not unicodedata.combining(ch))
        termo=normal(busca)
        digitos=re.sub(r"[^0-9]","",busca)
        def corresponde(c):
            if filtro!="todos" and c["status"]!=filtro: return False
            if not busca: return True
            return termo in normal(c["nome_1"]+" "+c["nome_2"]) or bool(digitos and not any(ch.isalpha() for ch in busca) and any(digitos in (c.get(k) or "") for k in ("telefone_1","telefone_2")))
        filtrados=[c for c in rows if corresponde(c)]
        return render_template("casais_admin.html",casais=filtrados[:1000],casais_cartao=[c for c in rows if c["status"]!="inativo"][:1000],eventos=eventos,
            busca=busca,filtro=filtro,total_filtrados=len(filtrados),contagens={v:sum(c["status"]==v for c in rows) for v in ("pendente","ativo","inativo")},telefone_formatado=telefone_formatado,
            periodo=periodo,inicio=inicio,fim=fim,total_casais=len(rows),
            lider_csrf=csrf(), total_pessoais=sum(e["tipo"]=="pessoal" for e in eventos),
            total_casamentos=sum(e["tipo"]=="casamento" for e in eventos))
    except Exception:
        return render_template("casais_admin.html",casais=[],indisponivel=True,lider_csrf=csrf()),503

CAMPOS=("nome_1","nome_2","telefone_1","telefone_2","nascimento_1","nascimento_2","casamento")
STATUS={"pendente","ativo","inativo"}

def ator_atual():
    if session.get("crm_admin_authenticated"):
        return ("secretaria:"+str(session.get("crm_admin_username") or "admin"))[:160]
    return ("lideranca:"+lider_config()[0])[:160]

@casais_bp.route("/app/casais/cadastro/<int:cid>",methods=["GET","POST"])
def editar_casal(cid):
    if not acesso_casais(): abort(403)
    if request.method=="POST": verificar_csrf()
    try:
        with closing(get_db_connection()) as conn:
            if not conn: raise ConnectionError()
            with conn.cursor() as cur:
                cur.execute("SELECT id,nome_1,nome_2,telefone_1,telefone_2,nascimento_1,nascimento_2,casamento,status FROM ministerio_casais WHERE id=%s"+(" FOR UPDATE" if request.method=="POST" else ""),(cid,))
                casal=cur.fetchone()
                if not casal: abort(404)
                if request.method=="GET":
                    cur.execute("SELECT ator,acao,campos,status_anterior,status_novo,criado_em FROM ministerio_casais_historico WHERE casal_id=%s ORDER BY id DESC LIMIT 100",(cid,))
                    return render_template("casais_editar.html",casal=casal,historico=cur.fetchall(),csrf=csrf())
                acao=request.form.get("acao")
                novo=casal["status"]
                valores=tuple(casal[k] for k in CAMPOS)
                if acao=="editar":
                    try: valores=validar_dados(request.form)
                    except (ValueError,TypeError):
                        return "Revise nomes, telefones e datas. Nenhuma alteração foi gravada.",400
                elif acao=="status":
                    novo=request.form.get("status")
                    if novo not in STATUS: abort(400)
                else: abort(400)
                campos=[k for k,v in zip(CAMPOS,valores) if casal[k]!=v]
                if novo!=casal["status"]: campos.append("status")
                if campos:
                    n1,n2,t1,t2,a1,a2,dt=valores
                    if acao=="editar":
                        cur.execute("""UPDATE ministerio_casais SET nome_1=%s,nome_2=%s,telefone_1=%s,telefone_2=%s,
                            nascimento_1=%s,nascimento_2=%s,casamento=%s,chave_cadastro=%s WHERE id=%s""",
                            (*valores,chave_casal(n1,n2,dt),cid))
                    else:
                        cur.execute("UPDATE ministerio_casais SET status=%s WHERE id=%s",(novo,cid))
                    cur.execute("""INSERT INTO ministerio_casais_historico
                        (casal_id,ator,acao,campos,status_anterior,status_novo,criado_em)
                        VALUES (%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP())""",
                        (cid,ator_atual(),acao,",".join(campos),casal["status"],novo))
            conn.commit()
        return redirect(url_for("casais.editar_casal",cid=cid),303)
    except Exception as exc:
        from werkzeug.exceptions import HTTPException
        if isinstance(exc,HTTPException): raise
        if getattr(exc,"args",()) and exc.args[0]==1062:
            return "Já existe cadastro com esses nomes e data de casamento. Nenhuma alteração foi gravada.",409
        logging.error("Falha na gestão de cadastro de casal (%s)",type(exc).__name__)
        return "Cadastro temporariamente indisponível. Verifique a migração do histórico.",503
