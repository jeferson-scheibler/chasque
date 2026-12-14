"""Seu gosto: o perfil em frases, para a pessoa ver o que o Chasque entendeu e apagar o que não serve.

Cada linha fala de um motivo (lugares.Tag) e sai de uma regra simples, com a prova ao lado:

- visitas com o motivo e nota média alta ou baixa;
- o que a pessoa respondeu em "Valeu a pena?" quando salvou o link por aquele motivo;
- motivo que ela salva muito, mas que nas visitas pesou pouco, ou que ainda não foi conferir;
- o motivo que mais pesa em cada ocasião;
- o que ela escolheu quando começou a usar o app.

Um motivo aparece em uma linha só, na primeira regra que o pega. Apagar a linha esquece o motivo
(GostoEsquecido): ele sai do perfil e das sugestões até a pessoa trazê-lo de volta.
"""

from collections import Counter, defaultdict

from lugares.models import Tag
from salvos.models import Intencao

from .models import GostoEsquecido, Ocasiao, PesoGosto, PreferenciaDeclarada, Registro

MINIMO_VISITAS = 2
MINIMO_SALVOS = 2
NOTA_BOA = 4.0
NOTA_RUIM = 2.5
NOTA_QUE_DECEPCIONA = 3.5
PESO_DA_OCASIAO = 1.0
MAXIMO_GOSTA = 3

COMECO_DA_OCASIAO = {
    Ocasiao.SOZINHO: "Quando você vai sozinho,",
    Ocasiao.CASAL: "Em casal,",
    Ocasiao.FAMILIA: "Com a família,",
    Ocasiao.AMIGOS: "Com amigos,",
    Ocasiao.TRABALHO: "A trabalho,",
    Ocasiao.GRUPO: "Em evento ou grupo,",
}


def numero(valor):
    return f"{valor:.1f}".replace(".", ",")


def visitas(n):
    return "1 visita" if n == 1 else f"{n} visitas"


def links(n):
    return "1 link" if n == 1 else f"{n} links"


def linhas_do_gosto(usuario):
    esquecidos = set(GostoEsquecido.objects.filter(usuario=usuario).values_list("tag_id", flat=True))
    tags = {t.id: t for t in Tag.objects.all()}

    notas = defaultdict(list)
    na_ocasiao = Counter()
    respostas = defaultdict(Counter)
    total_visitas = 0
    for registro in Registro.objects.filter(usuario=usuario).select_related("intencao").prefetch_related(
        "tags", "intencao__tags"
    ):
        total_visitas += 1
        for tag in registro.tags.all():
            notas[tag.id].append(registro.nota)
            na_ocasiao[(tag.id, registro.ocasiao)] += 1
        if registro.intencao and registro.expectativa:
            for tag in registro.intencao.tags.all():
                respostas[tag.id][registro.expectativa] += 1

    lidas = Intencao.objects.filter(
        salvo__usuario=usuario, estado__in=[Intencao.Estado.PRONTA, Intencao.Estado.CONFIRMADA]
    ).prefetch_related("tags")
    desejo = Counter()
    motivos_salvos = 0
    for intencao in lidas:
        ids = [t.id for t in intencao.tags.all()]
        motivos_salvos += bool(ids)
        desejo.update(ids)

    media = {tag_id: sum(n) / len(n) for tag_id, n in notas.items()}
    usados = set(esquecidos)
    linhas = []

    def linha(tag_id, tipo, antes, depois, prova=""):
        usados.add(tag_id)
        tag = tags[tag_id]
        linhas.append({"tag": tag.slug, "nome": tag.nome, "tipo": tipo, "antes": antes, "depois": depois, "prova": prova})

    gosta = sorted(
        (t for t, n in notas.items() if len(n) >= MINIMO_VISITAS and media[t] >= NOTA_BOA and t not in usados),
        key=lambda t: (-media[t], -len(notas[t]), tags[t].nome),
    )
    for tag_id in gosta[:MAXIMO_GOSTA]:
        linha(tag_id, "gosta", "Nas visitas com", f", a sua nota média é {numero(media[tag_id])}.",
              visitas(len(notas[tag_id])))

    for tag_id, contagem in sorted(respostas.items(), key=lambda i: (-sum(i[1].values()), tags[i[0]].nome)):
        total = sum(contagem.values())
        if tag_id in usados or total < MINIMO_VISITAS:
            continue
        valeu = contagem["sim"]
        if valeu:
            depois = f" valeu em {valeu} de {visitas(total)}."
        else:
            depois = f" não valeu em nenhuma das {visitas(total)}."
        linha(tag_id, "expectativa", "Quando salvou por", depois, "Pelo que você respondeu em Valeu a pena?")

    for tag_id, quantos in desejo.most_common():
        if tag_id in usados or quantos < MINIMO_SALVOS:
            continue
        if tag_id not in notas:
            linha(tag_id, "pendente", f"Você salvou {links(quantos)} por", " e ainda não foi conferir nenhum.")
        elif media[tag_id] < NOTA_QUE_DECEPCIONA:
            linha(tag_id, "contraste", f"Você salvou {links(quantos)} por",
                  f", mas nas visitas a nota média ficou em {numero(media[tag_id])}.", visitas(len(notas[tag_id])))

    por_ocasiao = defaultdict(list)
    for peso in PesoGosto.objects.filter(usuario=usuario).exclude(ocasiao=""):
        por_ocasiao[peso.ocasiao].append(peso)
    for ocasiao in Ocasiao.values:
        candidatos = [
            p for p in por_ocasiao[ocasiao]
            if p.peso >= PESO_DA_OCASIAO and na_ocasiao[(p.tag_id, ocasiao)] >= MINIMO_VISITAS and p.tag_id not in usados
        ]
        if candidatos:
            maior = max(candidatos, key=lambda p: (p.peso, -p.tag_id))
            linha(maior.tag_id, "ocasiao", COMECO_DA_OCASIAO[ocasiao], " é o que mais pesa.",
                  visitas(na_ocasiao[(maior.tag_id, ocasiao)]))

    for tag_id in sorted(
        (t for t, n in notas.items() if len(n) >= MINIMO_VISITAS and media[t] <= NOTA_RUIM and t not in usados),
        key=lambda t: (media[t], tags[t].nome),
    ):
        linha(tag_id, "nao_curte", "Nas visitas com", f", a nota média cai para {numero(media[tag_id])}.",
              visitas(len(notas[tag_id])))

    for tag_id in PreferenciaDeclarada.objects.filter(usuario=usuario).order_by("tag__nome").values_list(
        "tag_id", flat=True
    ):
        if tag_id not in usados:
            linha(tag_id, "declarada", "Você escolheu", " quando começou a usar o Chasque.")

    return {
        "linhas": linhas,
        "esquecidos": [
            {"tag": tags[t].slug, "nome": tags[t].nome} for t in sorted(esquecidos, key=lambda t: tags[t].nome)
        ],
        "visitas": total_visitas,
        "motivos_salvos": motivos_salvos,
    }
