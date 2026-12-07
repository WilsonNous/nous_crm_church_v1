"""Diretório de unidades: somente informações cadastradas."""
import logging
import re
from contextlib import closing
from database import get_db_connection
from utilitarios.texto import normalizar_texto

def normalizar(texto):
    return " ".join(re.findall(r"[a-z0-9]+", normalizar_texto(texto or "")))

def consultar():
    conn = get_db_connection()
    if conn is None:
        raise RuntimeError("Banco indisponível")
    with closing(conn):
        with conn.cursor() as cur:
            cur.execute("""SELECT nome,cidade,estado,pais,unidade,endereco,
                pastor_responsavel,whatsapp,instagram,horarios_cultos,google_maps_url
                FROM igrejas WHERE ativo=1 ORDER BY pais,id""")
            return cur.fetchall()

def responder(texto):
    t = normalizar(texto)
    menu = t == "7" or any(p in t for p in (
        "outras igrejas", "mais de cristo pelo mundo", "igrejas mais de cristo",
        "unidades mais de cristo", "extensoes mais de cristo"))
    # Evita consultar o banco para opções numéricas e mensagens comuns.
    contexto = bool(re.search(r"\b(igreja|igrejas|unidade|mais de cristo|endereco|cultos|pastor|whatsapp|moro|congregar)\b", t))
    curto = 0 < len(t.split()) <= 5 and not t.isdigit() and t not in {"oi","ola","bom dia","boa tarde","boa noite","menu","obrigado","obrigada","amem","paz","outro assunto","pedido de oracao"}
    if not (menu or contexto or curto):
        return None
    try:
        igrejas = consultar()
    except Exception:
        logging.exception("Diretório de igrejas indisponível")
        return "O diretório está temporariamente indisponível. Fale com nossa secretaria: (48) 99828-4104." if menu else None
    encontrados = []
    for igreja in igrejas:
        aliases = {normalizar(igreja.get(k)) for k in ("unidade", "cidade", "nome")}
        if igreja["unidade"] == "Milano":
            aliases.add("milao")
        if igreja["unidade"] == "Madrid":
            aliases.add("madri")
        # A palavra sede isolada é ambígua fora do contexto do diretório.
        if igreja["unidade"] == "Canasvieiras" and not menu and t not in {"canasvieiras", "mais de cristo canasvieiras"}:
            continue
        if any(a and (t == a or (contexto and re.search(r"\b"+re.escape(a)+r"\b", t))) for a in aliases):
            encontrados.append(igreja)
    if encontrados:
        blocos = []
        for i in encontrados:
            linhas = ["📍 *"+i["nome"]+"*", ", ".join(x for x in (i["cidade"],i["estado"],i["pais"]) if x)]
            for campo, rotulo in (("endereco","Endereço"),("pastor_responsavel","Liderança"),("whatsapp","WhatsApp"),("instagram","Instagram"),("horarios_cultos","Cultos"),("google_maps_url","Mapa")):
                if i.get(campo):
                    linhas.append(rotulo+": "+i[campo])
            blocos.append("\n".join(linhas))
        return "\n\n".join(blocos)+"\n\nPara informações ainda não cadastradas, fale com nossa secretaria: (48) 99828-4104. 🙏"
    if menu:
        brasil = [i["nome"] for i in igrejas if i["pais"] == "Brasil"]
        exterior = [i["nome"]+" – "+i["pais"] for i in igrejas if i["pais"] != "Brasil"]
        return ("🌎 *MAIS DE CRISTO PELO MUNDO*\n\n🇧🇷 *Brasil*\n"+
                "\n".join("📍 "+n for n in brasil)+"\n\n🌍 *Exterior*\n"+
                "\n".join("📍 "+n for n in exterior)+
                "\n\nDigite o nome da unidade que deseja conhecer. 🙏")
    if contexto and "mais de cristo" in t and "canasvieiras" not in t and re.search(r"\b(em|outra|unidade|moro)\b",t):
        return "Não encontrei essa unidade no nosso diretório. Digite 7 para consultar a lista ou fale com nossa secretaria: (48) 99828-4104."
    return None
