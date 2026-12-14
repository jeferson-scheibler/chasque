"""Roteiro da viagem: os lugares que a pessoa quis no baralho, divididos pelos dias e na ordem de um dia.

1. Divide os lugares em grupos perto uns dos outros, um por dia (k-médias simples, começando pelos lugares mais
   afastados entre si). Um dia que passa de MAXIMO_POR_DIA cede o lugar mais longe do centro para o dia
   mais perto que tem vaga.
2. Em cada dia, cada lugar ganha um momento (manhã, almoço, tarde, noite) pelo tipo, respeitando o horário do
   OpenStreetMap e as vagas de cada momento. O que não cabe fica de fora e volta para a pessoa ver.
3. Dia sem almoço ou sem janta ganha um restaurante das Sugestões perto do centro do dia, marcado como sugestão.
4. Cada dia vira um agenda.Roteiro ligado à viagem, no lugar do roteiro que a agenda tinha feito para esse dia.
"""

from django.db import transaction
from django.utils import timezone

from agenda.models import Parada, Roteiro
from agenda.roteiros import HORA_DO_MOMENTO, cidade_do_roteiro, km
from lugares import horarios
from lugares.ingressos import pedir as pedir_ingressos
from registros.sugestoes import sugerir

from .baralho import COMIDA, PASSEIO, dias_da_viagem, nome_comparavel

VAGAS = {"manha": 2, "almoco": 1, "tarde": 3, "noite": 1}
MAXIMO_POR_DIA = sum(VAGAS.values())
RAIO_DO_RESTAURANTE_KM = 15

MOMENTOS_DA_CATEGORIA = {
    "amenity=restaurant": ["almoco", "noite"],
    "amenity=bar": ["noite", "tarde"], "amenity=pub": ["noite", "tarde"], "amenity=biergarten": ["noite", "tarde"],
    "craft=brewery": ["tarde", "noite"], "amenity=theatre": ["noite", "tarde"], "amenity=cinema": ["noite", "tarde"],
    "amenity=cafe": ["manha", "tarde"], "shop=coffee": ["manha", "tarde"], "shop=bakery": ["manha", "tarde"],
    "shop=pastry": ["tarde", "manha"], "shop=confectionery": ["tarde", "manha"], "shop=chocolate": ["tarde", "manha"],
    "amenity=ice_cream": ["tarde", "manha"],
}


def preferencias(lugar):
    if lugar.categoria in MOMENTOS_DA_CATEGORIA:
        return MOMENTOS_DA_CATEGORIA[lugar.categoria]
    if lugar.categoria in PASSEIO:
        return ["tarde", "manha"]
    return ["tarde", "manha", "noite"]


class Ponto:
    """Centro de um grupo, com a mesma cara de um lugar para a função km."""

    def __init__(self, x, y):
        self.ponto = type("P", (), {"x": x, "y": y})()


def centro(lugares):
    return Ponto(sum(l.ponto.x for l in lugares) / len(lugares), sum(l.ponto.y for l in lugares) / len(lugares))


def dividir(lugares, dias):
    """Lista de `dias` listas de lugares, cada uma perto entre si."""
    if dias == 1 or len(lugares) <= 1:
        return [list(lugares)] + [[] for _ in range(dias - 1)]
    sementes = [min(lugares, key=lambda l: l.id)]
    while len(sementes) < dias:
        sementes.append(max(lugares, key=lambda l: min(km(l, s) for s in sementes)))
    centros = [Ponto(s.ponto.x, s.ponto.y) for s in sementes]
    for _ in range(12):
        grupos = [[] for _ in range(dias)]
        for lugar in lugares:
            grupos[min(range(dias), key=lambda i: km(lugar, centros[i]))].append(lugar)
        centros = [centro(g) if g else centros[i] for i, g in enumerate(grupos)]
    # dia cheio demais cede o lugar mais afastado do centro para o dia mais perto com vaga
    for i in range(dias):
        while len(grupos[i]) > MAXIMO_POR_DIA:
            com_vaga = [j for j in range(dias) if j != i and len(grupos[j]) < MAXIMO_POR_DIA]
            if not com_vaga:
                break
            lugar = max(grupos[i], key=lambda l: km(l, centros[i]))
            destino = min(com_vaga, key=lambda j: km(lugar, centros[j]))
            grupos[i].remove(lugar)
            grupos[destino].append(lugar)
    return grupos


def encaixar(lugares, dia):
    """(paradas, sobras). Primeiro cada lugar tenta os momentos que combinam com ele (passeios antes, que são o
    motivo da viagem, depois restaurantes, depois o resto da comida); quem não coube tenta os outros momentos.
    Restaurante fica no almoço ou na janta, e passeio nunca ocupa a vaga do almoço."""
    def prioridade(l):
        return (l.categoria in COMIDA, l.categoria != "amenity=restaurant", l.id)

    vagas = dict(VAGAS)
    paradas, sobrou = [], []

    def tentar(lugar, momentos):
        for m in momentos:
            if vagas[m] and horarios.estado(lugar.horario, dia, HORA_DO_MOMENTO[m]) != "fechado":
                vagas[m] -= 1
                paradas.append({"lugar": lugar, "momento": m, "salvo": True})
                return True
        return False

    for lugar in sorted(lugares, key=prioridade):
        if not tentar(lugar, preferencias(lugar)):
            sobrou.append(lugar)
    sobras = []
    for lugar in sobrou:
        if lugar.categoria == "amenity=restaurant":
            outros = []
        elif lugar.categoria in COMIDA:
            outros = [m for m in VAGAS if m not in preferencias(lugar)]
        else:
            outros = [m for m in ("manha", "tarde", "noite") if m not in preferencias(lugar)]  # passeio não é almoço
        if not tentar(lugar, outros):
            sobras.append(lugar)
    return paradas, sobras


def completar_refeicoes(usuario, paradas, dia, usados, nomes_usados):
    if not paradas:
        return paradas
    meio = centro([p["lugar"] for p in paradas])
    faltam = [m for m in ("almoco", "noite") if not any(p["momento"] == m for p in paradas)]
    if not faltam:
        return paradas
    from django.contrib.gis.geos import Point

    origem = {"tipo": "roteiro", "nome": "", "ponto": Point(meio.ponto.x, meio.ponto.y, srid=4326)}
    opcoes = sugerir(usuario, origem, raio_km=RAIO_DO_RESTAURANTE_KM, limite=12, quando=dia, tipo="restaurante")
    for m in faltam:
        for s in opcoes:
            lugar = s["lugar"]
            if (lugar.id in usados or nome_comparavel(lugar.nome) in nomes_usados
                    or horarios.estado(lugar.horario, dia, HORA_DO_MOMENTO[m]) == "fechado"):
                continue
            paradas.append({"lugar": lugar, "momento": m, "salvo": False})
            usados.add(lugar.id)
            nomes_usados.add(nome_comparavel(lugar.nome))
            break
    return paradas


def ordenar_dia(paradas):
    """Momentos na ordem do dia e, dentro de cada um, o mais perto da parada anterior. Testa cada lugar do
    primeiro momento como começo e fica com o caminho mais curto: o dia não abre com uma volta à toa."""
    momentos = [m for m in VAGAS if any(p["momento"] == m for p in paradas)]
    if not momentos:
        return []

    def caminho(comeco):
        saida = [comeco]
        for m in momentos:
            restantes = [p for p in paradas if p["momento"] == m and p is not comeco]
            while restantes:
                proxima = min(restantes, key=lambda p: km(saida[-1]["lugar"], p["lugar"]))
                restantes.remove(proxima)
                saida.append(proxima)
        return saida

    def total(lista):
        return sum(km(a["lugar"], b["lugar"]) for a, b in zip(lista, lista[1:]))

    primeiros = [p for p in paradas if p["momento"] == momentos[0]]
    return min((caminho(p) for p in primeiros), key=lambda c: (total(c), c[0]["lugar"].id))


@transaction.atomic
def montar(viagem):
    """Cria os roteiros da viagem (um por dia) e devolve (roteiros, sobras)."""
    usuario = viagem.usuario
    quero = [e.lugar for e in viagem.escolhas.filter(quer=True).select_related("lugar")]
    dias = dias_da_viagem(viagem)
    Roteiro.objects.filter(usuario=usuario, dia__in=dias).delete()
    Roteiro.objects.filter(plano=viagem).delete()

    usados = {l.id for l in quero}
    nomes_usados = {nome_comparavel(l.nome) for l in quero}
    roteiros, sobras = [], []
    for dia, lugares in zip(dias, dividir(quero, len(dias))):
        paradas, fora = encaixar(lugares, dia)
        sobras.extend(fora)
        paradas = ordenar_dia(completar_refeicoes(usuario, paradas, dia, usados, nomes_usados))
        if not paradas:
            continue
        cidade, fora_de_casa = cidade_do_roteiro(paradas, usuario.cidade_base)
        roteiro = Roteiro.objects.create(
            usuario=usuario, dia=dia, cidade=cidade, viagem=fora_de_casa, plano=viagem,
            notificado_em=timezone.now(),  # foi a pessoa que montou: não precisa de aviso
        )
        Parada.objects.bulk_create([
            Parada(roteiro=roteiro, lugar=p["lugar"], ordem=i, momento=p["momento"], salvo=p["salvo"])
            for i, p in enumerate(paradas)
        ])
        roteiros.append(roteiro)
        pedir_ingressos(p["lugar"] for p in paradas)
    return roteiros, sobras
