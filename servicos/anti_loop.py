"""Proteção conservadora contra automações externas."""
import logging
import re
import unicodedata
from contextlib import closing

from database import get_db_connection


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
    if menu_externo(texto):
        return "menu_externo"
    try:
        with closing(get_db_connection()) as conn:
            if not conn:
                return "banco_indisponivel"
            with conn.cursor() as cur:
                # Inclui a mensagem atual, gravada antes da avaliação.
                cur.execute("""
                    SELECT c.mensagem FROM conversas c
                    JOIN visitantes v ON v.id = c.visitante_id
                    WHERE v.telefone = %s AND c.tipo = 'recebida'
                    AND c.created_at >= NOW() - INTERVAL 60 SECOND
                    ORDER BY c.created_at DESC, c.id DESC LIMIT 20
                """, (numero,))
                mensagens = [r["mensagem"] for r in cur.fetchall()]
        # Retira uma ocorrência da mensagem atual para usar a mesma regra testada.
        atual = normalizar(texto)
        for i, mensagem in enumerate(mensagens):
            if normalizar(mensagem) == atual:
                del mensagens[i]
                break
        return avaliar(texto, mensagens)
    except Exception:
        logging.exception("Falha na verificação anti-loop")
        return "verificacao_indisponivel"
