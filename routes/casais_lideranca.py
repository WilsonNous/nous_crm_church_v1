"""Ministry-only login, manual communications and aggregate reports."""
import secrets
import time
import logging
from collections import deque
from threading import Lock
from contextlib import closing
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from flask import Blueprint, request, session, redirect, render_template, abort
from werkzeug.security import check_password_hash
from database import get_db_connection
from servicos.casais_acesso import acesso_casais,lider_config,versao_credencial
from servicos.casais_aniversarios import aniversarios

bp=Blueprint("casais_lideranca",__name__)
_tentativas=deque()
_lock=Lock()

def csrf():
    return session.setdefault("casais_lider_csrf",secrets.token_urlsafe(32))

def verificar_csrf():
    token=session.get("casais_lider_csrf","")
    if not token or not secrets.compare_digest(token,request.form.get("csrf","")):
        abort(403)

def admitir():
    agora=time.monotonic()
    with _lock:
        while _tentativas and agora-_tentativas[0]>=300:
            _tentativas.popleft()
        if len(_tentativas)>=12: return False
        _tentativas.append(agora)
        return True

@bp.after_request
def headers(response):
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Robots-Tag"]="noindex, nofollow"
    return response

@bp.route("/casais/login",methods=["GET","POST"])
def login():
    if request.method=="GET":
        if acesso_casais(): return redirect("/app/casais")
        return render_template("casais_login.html",csrf=csrf())
    verificar_csrf()
    if not admitir():
        return render_template("casais_login.html",csrf=csrf(),erro="Muitas tentativas. Aguarde cinco minutos."),429
    user,hash_=lider_config()
    login=request.form.get("usuario","").strip()
    senha=request.form.get("senha","")
    if not user or not hash_:
        return render_template("casais_login.html",csrf=csrf(),erro="Acesso da liderança ainda não configurado."),503
    if len(login)>120 or len(senha)>256:
        return render_template("casais_login.html",csrf=csrf(),erro="Credenciais inválidas."),401
    try:
        valido=check_password_hash(hash_,senha)
    except (ValueError,TypeError):
        valido=False
    if not valido or not secrets.compare_digest(login.encode(),user.encode()):
        return render_template("casais_login.html",csrf=csrf(),erro="Credenciais inválidas."),401
    session.clear()
    session["casais_credencial"]=versao_credencial()
    session["casais_expira"]=time.time()+8*3600
    return redirect("/app/casais",303)

@bp.post("/app/casais/sair")
def sair():
    if not acesso_casais(): abort(403)
    verificar_csrf()
    session.clear()
    return redirect("/casais/login",303)

@bp.get("/app/casais/relatorios")
def relatorios():
    if not acesso_casais(): abort(403)
    hoje=datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    try:
        ano=int(request.args.get("ano",hoje.year))
        if not 1900<=ano<=hoje.year: raise ValueError()
    except ValueError:
        abort(400)
    inicio=f"{ano:04d}-01-01"
    fim=f"{ano+1:04d}-01-01"
    try:
        with closing(get_db_connection()) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) total FROM ministerio_casais")
                total=cur.fetchone()["total"]
                cur.execute("""SELECT COUNT(*) total FROM ministerio_casais
                    WHERE criado_em >= %s AND criado_em < %s""",(inicio,fim))
                novos=cur.fetchone()["total"]
                cur.execute("""SELECT e.id,e.titulo,e.inicio,e.capacidade,
                    COUNT(i.id) inscricoes,
                    SUM(CASE WHEN i.status='inscrito' THEN 1 ELSE 0 END) pendentes,
                    SUM(CASE WHEN i.status='confirmado' THEN 1 ELSE 0 END) confirmados,
                    SUM(CASE WHEN i.status='presente' THEN 1 ELSE 0 END) presentes,
                    SUM(CASE WHEN i.status='cancelado' THEN 1 ELSE 0 END) cancelados
                    FROM ministerio_casais_eventos e LEFT JOIN ministerio_casais_inscricoes i ON i.evento_id=e.id
                    WHERE e.inicio >= %s AND e.inicio < %s
                    GROUP BY e.id,e.titulo,e.inicio,e.capacidade ORDER BY e.inicio,e.id""",(inicio,fim))
                eventos=cur.fetchall()
        return render_template("casais_relatorios.html",ano=ano,ano_atual=hoje.year,total=total,novos=novos,eventos=eventos,
            presentes=sum(int(e["presentes"]) for e in eventos))
    except Exception:
        logging.error("Falha no relatório de casais")
        return render_template("casais_relatorios.html",ano=ano,ano_atual=hoje.year,indisponivel=True),503

@bp.get("/app/casais/notificacoes")
def notificacoes():
    if not acesso_casais(): abort(403)
    hoje=datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    fim=hoje+timedelta(days=6)
    try:
        with closing(get_db_connection()) as conn:
            with conn.cursor() as cur:
                cur.execute("""SELECT id,nome_1,nome_2,nascimento_1,nascimento_2,casamento,status
                    FROM ministerio_casais""")
                casais=cur.fetchall()
                cur.execute("""SELECT titulo,inicio,local_evento FROM ministerio_casais_eventos
                    WHERE publicado=1 AND inicio >= %s AND inicio < %s ORDER BY inicio""",
                    (hoje,fim+timedelta(days=1)))
                eventos=cur.fetchall()
        datas=aniversarios(casais,hoje,fim)
        # No contact numbers, ages or names in the ready-to-share group announcement.
        texto=("Ministério de Casais • Mais de Cristo Canasvieiras\n"
            f"Agenda de {hoje:%d/%m} a {fim:%d/%m}\n"
            f"Aniversários de casamento: {sum(e['tipo']=='casamento' for e in datas)}\n"
            f"Aniversários pessoais: {sum(e['tipo']=='pessoal' for e in datas)}\n")
        for e in eventos:
            texto+=f"{e['inicio']:%d/%m às %H:%M} — {e['titulo']} • {e['local_evento']}\n"
        texto+="Confira os eventos: https://nous-crm-church-v1.onrender.com/casais/eventos"
        return render_template("casais_notificacoes.html",datas=datas,eventos=eventos,texto=texto,inicio=hoje,fim=fim)
    except Exception:
        logging.error("Falha na agenda de notificações de casais")
        return render_template("casais_notificacoes.html",indisponivel=True),503
