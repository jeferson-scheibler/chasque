"""O baralho da viagem: os lugares das cidades escolhidas, um por carta, na ordem em que vale mostrar.

- Entram passeios, comida e compras típicas. Hospedagem fica de fora (a pessoa não escolhe hotel arrastando).
- Lugar repetido no OpenStreetMap (mesmo nome a menos de DISTANCIA_REPETIDO metros) vira uma carta só.
- Lugar fechado em todos os dias da viagem, pelo horário do OSM, não entra.
- Pontos = peso do tipo de lugar (numa viagem, passeio vem antes de compra) + o gosto da pessoa nos motivos do
  lugar, com as mesmas contas das Sugestões (perfil, preferências, raridade, motivos da comunidade).
  Lugar da lista "Quero conhecer" ganha um bônus. Já visitado vale menos, mas entra: pode valer voltar.
- Variedade: a carta seguinte não repete a categoria da anterior nem o terceiro do mesmo grupo seguido.
"""

import hashlib
import unicodedata
from collections import defaultdict
from datetime import timedelta

from lugares import horarios
from lugares.models import Lugar
from lugares.osm import nome_da_categoria
from registros.models import Registro
from registros.sugestoes import FATOR_COMUNIDADE, pesos_da_pessoa, raridade
from salvos.models import Salvo

from agenda.roteiros import HOSPEDAGEM, km

DISTANCIA_REPETIDO = 0.5  # km
BONUS_SALVO = 0.8
FATOR_VISITADO = 0.5
BONUS_HORARIO = 0.1
BONUS_POR_MOTIVO = 0.02  # lugar com mais informação no mapa vale um pouco mais
MAXIMO_MOTIVOS_DO_BONUS = 5

PASSEIO = {
    "tourism=attraction", "tourism=museum", "tourism=viewpoint", "tourism=gallery", "tourism=theme_park",
    "tourism=zoo", "leisure=park", "leisure=nature_reserve", "leisure=garden", "leisure=water_park",
    "natural=waterfall", "waterway=waterfall", "amenity=arts_centre", "amenity=theatre", "historic=monument",
    "historic=memorial", "historic=ruins", "historic=castle", "historic=archaeological_site", "historic=building",
    "historic=manor", "historic=mill", "craft=winery",
}
COMIDA = {
    "amenity=restaurant", "amenity=cafe", "amenity=bar", "amenity=pub", "amenity=biergarten", "amenity=ice_cream",
    "shop=chocolate", "shop=pastry", "shop=confectionery", "shop=bakery", "shop=coffee", "craft=brewery",
    "craft=distillery", "shop=cheese",
}
FORA = HOSPEDAGEM | {"tourism=picnic_site", "amenity=food_court", "amenity=fast_food", "amenity=nightclub"}
PESO_DO_GRUPO = {"passeio": 1.0, "comida": 0.6, "outro": 0.3}


def grupo(categoria):
    if categoria in PASSEIO:
        return "passeio"
    if categoria in COMIDA:
        return "comida"
    return "outro"


def nome_comparavel(nome):
    sem = "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c))
    return " ".join(sem.lower().replace("&", " e ").replace("-", " ").split())


def dias_da_viagem(viagem):
    return [viagem.inicio + timedelta(days=i) for i in range(viagem.dias)]


def sem_repetidos(lugares):
    """Um lugar por nome a menos de DISTANCIA_REPETIDO; fica o que tem mais informação (horário, motivos)."""
    por_nome = defaultdict(list)
    for lugar in lugares:
        por_nome[nome_comparavel(lugar.nome)].append(lugar)
    saida = []
    for iguais in por_nome.values():
        iguais.sort(key=lambda l: (-bool(l.horario), -len(l.tags.all()), l.id))
        ficam = []
        for lugar in iguais:
            if all(km(lugar, f) > DISTANCIA_REPETIDO for f in ficam):
                ficam.append(lugar)
        saida.extend(ficam)
    return saida


def candidatos(viagem):
    nomes = [c.nome for c in viagem.cidades.all()]
    filtro = Lugar.objects.none()
    for nome in nomes:
        filtro = filtro | Lugar.objects.filter(cidade__iexact=nome)
    lugares = (
        filtro.exclude(categoria__in=FORA).exclude(categoria="").exclude(nome="")
        .prefetch_related("tags", "motivos_comunidade__tag")
    )
    dias = dias_da_viagem(viagem)
    abertos = [l for l in lugares if nome_da_categoria(l.categoria) and
               any(horarios.estado(l.horario, d) != "fechado" for d in dias)]
    return sem_repetidos(abertos)


def pontuar(viagem, lugares):
    usuario = viagem.usuario
    pesos = pesos_da_pessoa(usuario)
    fator = raridade()
    salvos = set(Salvo.objects.filter(usuario=usuario, lugar__isnull=False).values_list("lugar_id", flat=True))
    visitados = set(Registro.objects.filter(usuario=usuario).values_list("lugar_id", flat=True))
    cartas = []
    for lugar in lugares:
        comunidade = {m.tag.slug: m.pessoas for m in lugar.motivos_comunidade.all()}
        slugs = sorted({t.slug for t in lugar.tags.all()} | set(comunidade))

        def valor(s):
            return pesos.get(s, 0) * fator.get(s, 1) * (FATOR_COMUNIDADE if s in comunidade else 1)

        g = grupo(lugar.categoria)
        pontos = PESO_DO_GRUPO[g] + max(0.0, sum(valor(s) for s in slugs))
        pontos += BONUS_POR_MOTIVO * min(len(slugs), MAXIMO_MOTIVOS_DO_BONUS)
        if lugar.horario:
            pontos += BONUS_HORARIO
        if lugar.id in salvos:
            pontos += BONUS_SALVO
        if lugar.id in visitados:
            pontos *= FATOR_VISITADO
        cartas.append({
            "lugar": lugar,
            "grupo": g,
            "pontos": round(pontos, 4),
            "motivos": slugs,
            "combina": sorted((s for s in slugs if pesos.get(s, 0) > 0), key=lambda s: (-valor(s), s))[:3],
            "comunidade": comunidade,
            "salvo": lugar.id in salvos,
            "visitado": lugar.id in visitados,
            "km_da_base": round(km(viagem.cidade_base, lugar), 1),
        })
    return cartas


def embaralhado(viagem_id, lugar_id):
    """Desempate fixo por viagem: sem isso, lugares com os mesmos pontos viriam em ordem alfabética."""
    return hashlib.sha1(f"{viagem_id}:{lugar_id}".encode()).hexdigest()


def variar(cartas, viagem_id=0):
    """Pela ordem dos pontos, mas sem repetir a categoria da carta anterior nem três do mesmo grupo seguidos."""
    restantes = sorted(cartas, key=lambda c: (-c["pontos"], embaralhado(viagem_id, c["lugar"].id)))
    saida = []
    while restantes:
        escolhida = restantes[0]
        for carta in restantes:
            mesma_categoria = saida and carta["lugar"].categoria == saida[-1]["lugar"].categoria
            tres_iguais = len(saida) >= 2 and saida[-1]["grupo"] == saida[-2]["grupo"] == carta["grupo"]
            if not mesma_categoria and not tres_iguais:
                escolhida = carta
                break
        restantes.remove(escolhida)
        saida.append(escolhida)
    return saida


def baralho(viagem):
    """Todas as cartas da viagem, na ordem; as já escolhidas ficam de fora."""
    escolhidos = set(viagem.escolhas.values_list("lugar_id", flat=True))
    lugares = [l for l in candidatos(viagem) if l.id not in escolhidos]
    return variar(pontuar(viagem, lugares), viagem.id)
