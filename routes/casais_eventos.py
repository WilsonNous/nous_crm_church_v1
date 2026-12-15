"""Public event enrollment and session-protected event administration."""
import secrets
import re
import logging
from contextlib import closing
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Blueprint, render_template, request, session, redirect, abort, jsonify, url_for
from database import get_db_connection
from routes.casais import _admitir_cadastro
from servicos.casais_acesso import acesso_casais

bp=Blueprint("casais_eventos",__name__)
TZ=ZoneInfo("America/Sao_Paulo")

def agora():
    return datetime.now(TZ).replace(tzinfo=None)

@bp.after_request
def headers(response):
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Robots-Tag"]="noindex, nofollow"
    return response

def admin():
    if not acesso_casais():
        abort(403)
    if request.method=="POST":
        token=session.get("casais_eventos_csrf","")
        if not token or not secrets.compare_digest(token,request.form.get("csrf","")):
            abort(403)

def texto(d,k,limite,minimo=1):
    v=d.get(k)
    if not isinstance(v,str) or not minimo<=len(v.strip())<=limite:
        raise ValueError(k)
    return v.strip()

def telefone(d):
    raw=texto(d,"telefone",32)
    t=re.sub(r"[^0-9]","",raw)
    if len(t) in (12,13) and t.startswith("55"):
        t=t[2:]
    if not re.fullmatch(r"[1-9][0-9]{9,10}",t):
        raise ValueError("telefone")
    return t

def listar(publico=False):
    with closing(get_db_connection()) as conn:
        with conn.cursor() as cur:
            sql="""SELECT e.id,e.titulo,e.descricao,e.inicio,e.local_evento,e.capacidade,e.publicado,
                (SELECT COUNT(*) FROM ministerio_casais_inscricoes i
                 WHERE i.evento_id=e.id AND i.status<>'cancelado') AS ocupadas
                FROM ministerio_casais_eventos e"""
            if publico:
                cur.execute(sql+" WHERE e.publicado=1 AND e.inicio>%s ORDER BY e.inicio LIMIT 100",(agora(),))
            else:
                cur.execute(sql+" ORDER BY e.inicio DESC LIMIT 200")
            return cur.fetchall()

@bp.get("/casais/eventos")
def publicos():
    try:
        return render_template("casais_eventos_publico.html",eventos=listar(True))
    except Exception:
        return render_template("casais_eventos_publico.html",eventos=[],indisponivel=True),503

@bp.post("/api/public/casais/eventos/inscrever")
def inscrever():
    if not _admitir_cadastro():
        return jsonify(error="Muitas tentativas. Aguarde um minuto."),429
    if request.content_length is None or request.content_length>8000:
        return jsonify(error="Tamanho inválido."),413
    d=request.get_json(silent=True)
    if not isinstance(d,dict):
        return jsonify(error="Dados inválidos."),400
    if d.get("website"):
        return jsonify(message="Solicitação recebida."),202
    try:
        eid=d.get("evento_id")
        if type(eid) is not int or not 0<eid<2**63 or d.get("consentimento") is not True:
            raise ValueError()
        n1,n2=texto(d,"nome_1",120,3),texto(d,"nome_2",120,3)
        tel=telefone(d)
    except ValueError:
        return jsonify(error="Revise os dados e a autorização."),400
    try:
        with closing(get_db_connection()) as conn:
            with conn.cursor() as cur:
                # Every admission and status change locks the parent event first.
                cur.execute("SELECT id,capacidade,publicado,inicio FROM ministerio_casais_eventos WHERE id=%s FOR UPDATE",(eid,))
                e=cur.fetchone()
                if not e or not e["publicado"] or e["inicio"]<=agora():
                    return jsonify(error="Evento indisponível."),409
                cur.execute("SELECT id FROM ministerio_casais_inscricoes WHERE evento_id=%s AND telefone=%s FOR UPDATE",(eid,tel))
                if cur.fetchone():
                    return jsonify(message="Solicitação recebida. Consulte a liderança para confirmar."),202
                cur.execute("SELECT COUNT(*) AS total FROM ministerio_casais_inscricoes WHERE evento_id=%s AND status<>'cancelado'",(eid,))
                if cur.fetchone()["total"]>=e["capacidade"]:
                    return jsonify(error="Não há vagas disponíveis."),409
                cur.execute("""INSERT INTO ministerio_casais_inscricoes
                  (evento_id,nome_1,nome_2,telefone,consentimento_em)
                  VALUES (%s,%s,%s,%s,UTC_TIMESTAMP())""",(eid,n1,n2,tel))
            conn.commit()
        return jsonify(message="Solicitação recebida. Consulte a liderança para confirmar."),202
    except Exception:
        logging.error("Falha na inscrição de casais")
        return jsonify(error="Inscrição temporariamente indisponível."),503

@bp.get("/app/casais/eventos")
def painel():
    admin()
    token=session.setdefault("casais_eventos_csrf",secrets.token_urlsafe(32))
    try:
        eventos=listar()
        return render_template("casais_eventos_admin.html",eventos=eventos,csrf=token)
    except Exception:
        return render_template("casais_eventos_admin.html",eventos=[],csrf=token,indisponivel=True),503

@bp.post("/app/casais/eventos/criar")
def criar():
    admin()
    try:
        d=request.form
        titulo=texto(d,"titulo",120)
        descricao=texto(d,"descricao",1000)
        local=texto(d,"local_evento",180)
        inicio=datetime.strptime(d.get("inicio",""),"%Y-%m-%dT%H:%M")
        capacidade=int(d.get("capacidade",""))
        if inicio<=agora() or not 1<=capacidade<=10000:
            raise ValueError()
    except (ValueError,TypeError):
        return "Revise os dados do evento.",400
    try:
        with closing(get_db_connection()) as conn:
            with conn.cursor() as cur:
                cur.execute("""INSERT INTO ministerio_casais_eventos
                   (titulo,descricao,inicio,local_evento,capacidade,publicado)
                   VALUES (%s,%s,%s,%s,%s,0)""",(titulo,descricao,inicio,local,capacidade))
            conn.commit()
        return redirect(url_for("casais_eventos.painel"),303)
    except Exception:
        return "Evento temporariamente indisponível.",503

@bp.get("/app/casais/eventos/<int:eid>")
def detalhe(eid):
    admin()
    token=session.setdefault("casais_eventos_csrf",secrets.token_urlsafe(32))
    with closing(get_db_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM ministerio_casais_eventos WHERE id=%s",(eid,))
            e=cur.fetchone()
            if not e: abort(404)
            cur.execute("SELECT id,nome_1,nome_2,telefone,status FROM ministerio_casais_inscricoes WHERE evento_id=%s ORDER BY nome_1,id",(eid,))
            inscritos=cur.fetchall()
    return render_template("casais_eventos_detalhe.html",evento=e,inscritos=inscritos,csrf=token)

@bp.post("/app/casais/eventos/<int:eid>/publicar")
def publicar(eid):
    admin()
    v=request.form.get("publicado")
    if v not in ("0","1"): abort(400)
    with closing(get_db_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT inicio FROM ministerio_casais_eventos WHERE id=%s FOR UPDATE",(eid,))
            e=cur.fetchone()
            if not e: abort(404)
            if v=="1" and e["inicio"]<=agora(): abort(409)
            cur.execute("UPDATE ministerio_casais_eventos SET publicado=%s WHERE id=%s",(int(v),eid))
        conn.commit()
    return redirect(url_for("casais_eventos.detalhe",eid=eid),303)

@bp.post("/app/casais/eventos/<int:eid>/inscricoes/<int:iid>/status")
def status(eid,iid):
    admin()
    novo=request.form.get("status")
    if novo not in ("inscrito","confirmado","presente","cancelado"): abort(400)
    with closing(get_db_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT capacidade FROM ministerio_casais_eventos WHERE id=%s FOR UPDATE",(eid,))
            e=cur.fetchone()
            if not e: abort(404)
            cur.execute("SELECT status FROM ministerio_casais_inscricoes WHERE id=%s AND evento_id=%s FOR UPDATE",(iid,eid))
            i=cur.fetchone()
            if not i: abort(404)
            if i["status"]=="cancelado" and novo!="cancelado":
                cur.execute("SELECT COUNT(*) AS total FROM ministerio_casais_inscricoes WHERE evento_id=%s AND status<>'cancelado'",(eid,))
                if cur.fetchone()["total"]>=e["capacidade"]: abort(409)
            cur.execute("UPDATE ministerio_casais_inscricoes SET status=%s WHERE id=%s AND evento_id=%s",(novo,iid,eid))
        conn.commit()
    return redirect(url_for("casais_eventos.detalhe",eid=eid),303)
