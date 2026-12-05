"""Proteção conservadora contra automações externas."""
import logging
import re
import unicodedata
from contextlib import closing, contextmanager

from database import get_db_connection, _telefone_db


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto.casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def menu_externo(texto):
    t = normalizar(texto)
    return bool(
        re.match(r"^(?:ops )?(?:me )?(?:por favor )?(?:informe|digite) (?:o )?seu (?:nome completo|cpf|numero de protocolo)\b", t)
        or re.match(r"^(?:ola )?(?:sou|eu sou) (?:o |a )?(?:assistente virtual|atendente virtual)\b", t)
        or re.match(r"^(?:por favor )?(?:selecione|escolha) uma das opcoes abaixo\b", t)
    )


def avaliar(texto, anteriores):
    if menu_externo(texto):
        return "menu_externo"
    atual = normalizar(texto)
    # Comandos curtos podem ser repetidos legitimamente.
    if len(atual) >= 15 and sum(normalizar(m) == atual for m in anteriores) >= 2:
        return "mensagem_repetida"
    return None


def motivo_bloqueio(numero, texto):
    try:
        conn = get_db_connection()
        if not conn:
            return "banco_indisponivel"
        with closing(conn):
            with conn.cursor() as cur:
                # A suspensão é derivada do histórico persistente, sem DDL.
                cur.execute("""
                    SELECT c.mensagem, c.created_at >= NOW() - INTERVAL 60 SECOND AS recente
                    FROM conversas c JOIN visitantes v ON v.id = c.visitante_id
                    WHERE v.telefone = %s AND c.tipo = 'recebida'
                    AND c.created_at >= NOW() - INTERVAL 5 MINUTE
                    ORDER BY c.created_at DESC, c.id DESC LIMIT 100
                """, (_telefone_db(numero),))
                rows = cur.fetchall()
        if menu_externo(texto):
            return "menu_externo"
        if any(menu_externo(r["mensagem"]) for r in rows):
            return "suspensao_temporaria"
        mensagens = [r["mensagem"] for r in rows if r["recente"]]
        atual = normalizar(texto)
        for i, mensagem in enumerate(mensagens):
            if normalizar(mensagem) == atual:
                del mensagens[i]
                break
        return avaliar(texto, mensagens)
    except Exception:
        logging.exception("Falha na verificação anti-loop")
        return "verificacao_indisponivel"


def motivo_saida(numero, envio_id, mensagem):
    """Evita novo fallback quando já existe envio recente ou anterior em curso."""
    try:
        conn = get_db_connection()
        if not conn:
            return "anti_loop_banco_indisponivel"
        with closing(conn):
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT id FROM fila_envios
                    WHERE numero = %s AND id <> %s AND mensagem = %s
                    AND created_at >= NOW() - INTERVAL 5 MINUTE
                    AND (status = 'enviado' OR
                         (status IN ('pendente', 'processando') AND id < %s))
                    LIMIT 1
                """, (numero, envio_id, mensagem, envio_id))
                if cur.fetchone():
                    return "anti_loop_fallback_repetido"
        return None
    except Exception:
        logging.exception("Falha na proteção de saída")
        return "anti_loop_verificacao_indisponivel"


@contextmanager
def lock_fallback(numero):
    """Serializa a verificação e o envio entre workers MySQL."""
    conn = get_db_connection()
    if not conn:
        raise RuntimeError("Banco indisponível para lock anti-loop")
    nome = "crm:anti-loop:" + str(numero)
    acquired = False
    with closing(conn):
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", (nome,))
                acquired = (cur.fetchone() or {}).get("acquired") == 1
            if not acquired:
                raise RuntimeError("Lock anti-loop indisponível")
            yield
        finally:
            if acquired:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (nome,))
