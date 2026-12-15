"""Recurring anniversaries, independent of database and presentation."""
from calendar import monthrange
from datetime import date, timedelta

BODAS = {1:"Papel",2:"Algodão",3:"Trigo",4:"Flores",5:"Madeira",
         10:"Estanho",15:"Cristal",20:"Porcelana",25:"Prata",
         30:"Pérola",35:"Coral",40:"Esmeralda",45:"Rubi",
         50:"Ouro",55:"Ametista",60:"Diamante",65:"Platina",
         70:"Vinho",75:"Brilhante",80:"Carvalho"}

def ocorrencia(original, ano):
    # Operational convention: February 29 is celebrated on February 28 in non-leap years.
    return date(ano, original.month, min(original.day, monthrange(ano, original.month)[1]))

def anos_completos(original, hoje):
    return max(0, hoje.year-original.year-int(hoje < ocorrencia(original, hoje.year)))

def janela(hoje, periodo):
    inicio_mes=hoje.replace(day=1)
    proximo=(inicio_mes+timedelta(days=32)).replace(day=1)
    if periodo=="hoje": return hoje, hoje
    if periodo=="7dias": return hoje, hoje+timedelta(days=6)
    if periodo=="proximo": return proximo, (proximo+timedelta(days=32)).replace(day=1)-timedelta(days=1)
    return inicio_mes, proximo-timedelta(days=1)

def aniversarios(casais, inicio, fim):
    eventos=[]
    for c in casais:
        if c.get('status') == 'inativo': continue
        for campo,tipo,nome in (
            ("casamento","casamento",c["nome_1"]+" e "+c["nome_2"]),
            ("nascimento_1","pessoal",c["nome_1"]),
            ("nascimento_2","pessoal",c["nome_2"])):
            original=c.get(campo)
            if not original: continue
            for ano in range(inicio.year,fim.year+1):
                dia=ocorrencia(original,ano)
                if not inicio<=dia<=fim or dia<=original: continue
                anos=ano-original.year
                eventos.append(dict(data=dia,tipo=tipo,nome=nome,anos=anos,
                    bodas=BODAS.get(anos) if tipo=="casamento" else None,
                    status=c["status"],id=c["id"]))
    return sorted(eventos,key=lambda e:(e["data"],e["tipo"],e["nome"].casefold(),e["id"]))
