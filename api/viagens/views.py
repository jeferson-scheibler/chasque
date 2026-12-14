from datetime import timedelta

from django.contrib.gis.measure import D
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from agenda.roteiros import km
from lugares import horarios
from lugares.ingressos import pedir as pedir_ingressos
from lugares.models import Cidade, Lugar
from lugares.serializers import LugarSerializer

from .baralho import FORA, baralho, candidatos, dias_da_viagem
from .models import Escolha, Viagem
from .roteiro import montar

RAIO_DAS_CIDADES_KM = 50
MINIMO_DE_LUGARES = 3
MAXIMO_CIDADES = 8
CARTAS_POR_VEZ = 12
DIAS_A_FRENTE = 60


class CidadesProximasView(APIView):
    """GET /api/viagens/cidades/?base=ID: cidades num raio da base, da mais perto para a mais longe, com quantos
    lugares de viagem cada uma tem. Cidades com poucos lugares na base não aparecem."""

    def get(self, request):
        base = get_object_or_404(Cidade, pk=request.query_params.get("base") or 0)
        perto = Cidade.objects.filter(ponto__dwithin=(base.ponto, D(km=RAIO_DAS_CIDADES_KM)))
        saida = []
        for cidade in perto:
            n = Lugar.objects.filter(cidade__iexact=cidade.nome).exclude(categoria__in=FORA).count()
            if n >= MINIMO_DE_LUGARES or cidade.id == base.id:
                saida.append({"id": cidade.id, "nome": cidade.nome, "lugares": n, "km": round(km(base, cidade))})
        saida.sort(key=lambda c: (c["id"] != base.id, c["km"], c["nome"]))
        return Response(saida)


class ViagemEntrada(serializers.Serializer):
    cidade_base = serializers.PrimaryKeyRelatedField(queryset=Cidade.objects.all())
    cidades = serializers.PrimaryKeyRelatedField(queryset=Cidade.objects.all(), many=True)
    inicio = serializers.DateField()
    dias = serializers.IntegerField(min_value=1, max_value=3)

    def validate_cidades(self, cidades):
        if not cidades:
            raise serializers.ValidationError("Escolha pelo menos uma cidade.")
        if len(cidades) > MAXIMO_CIDADES:
            raise serializers.ValidationError(f"Escolha até {MAXIMO_CIDADES} cidades.")
        return cidades

    def validate_inicio(self, inicio):
        hoje = timezone.localdate()
        if inicio < hoje or inicio > hoje + timedelta(days=DIAS_A_FRENTE):
            raise serializers.ValidationError("Escolha um dia de hoje até daqui a dois meses.")
        return inicio


def resumo(viagem):
    quero = list(viagem.escolhas.filter(quer=True).select_related("lugar").order_by("-criada_em", "-id"))
    return {
        "id": viagem.id,
        "cidade_base": {"id": viagem.cidade_base_id, "nome": viagem.cidade_base.nome},
        # a cidade onde a pessoa fica vem primeiro, depois as outras pela ordem do nome
        "cidades": [{"id": c.id, "nome": c.nome} for c in sorted(
            viagem.cidades.all(), key=lambda c: (c.id != viagem.cidade_base_id, c.nome))],
        "inicio": viagem.inicio,
        "dias": viagem.dias,
        "quero": [{"id": e.lugar_id, "nome": e.lugar.nome, "categoria": e.lugar.categoria} for e in quero],
        "pulados": viagem.escolhas.filter(quer=False).count(),
        "roteiros": [{"id": r.id, "dia": r.dia} for r in viagem.roteiros.order_by("dia")],
    }


def viagens_da_pessoa(usuario):
    return Viagem.objects.filter(usuario=usuario).select_related("cidade_base").prefetch_related("cidades")


class ViagensView(APIView):
    """GET: a viagem mais recente que ainda não acabou (ou null). POST: começa uma viagem."""

    def get(self, request):
        hoje = timezone.localdate()
        for viagem in viagens_da_pessoa(request.user):
            if dias_da_viagem(viagem)[-1] >= hoje:
                return Response(resumo(viagem))
        return Response(None)

    def post(self, request):
        entrada = ViagemEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        cidades = list(dict.fromkeys([dados["cidade_base"], *dados["cidades"]]))
        viagem = Viagem.objects.create(usuario=request.user, cidade_base=dados["cidade_base"],
                                       inicio=dados["inicio"], dias=dados["dias"])
        viagem.cidades.set(cidades)
        return Response(resumo(viagem), status=status.HTTP_201_CREATED)


class ViagemView(APIView):
    def get(self, request, pk):
        return Response(resumo(get_object_or_404(viagens_da_pessoa(request.user), pk=pk)))

    def delete(self, request, pk):
        get_object_or_404(viagens_da_pessoa(request.user), pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def carta(c, dias):
    lugar = c["lugar"]
    horario = next((horarios.texto_do_dia(lugar.horario, d) for d in dias
                    if horarios.estado(lugar.horario, d) == "aberto"), "")
    return {
        "lugar": LugarSerializer(lugar).data,
        "grupo": c["grupo"],
        "motivos": c["motivos"],
        "combina": c["combina"],
        "salvo": c["salvo"],
        "visitado": c["visitado"],
        "km_da_base": c["km_da_base"],
        "horario": horario,
    }


class BaralhoView(APIView):
    """GET: as próximas cartas (ainda sem escolha) e quantas faltam no total."""

    def get(self, request, pk):
        viagem = get_object_or_404(viagens_da_pessoa(request.user), pk=pk)
        cartas = baralho(viagem)
        dias = dias_da_viagem(viagem)
        return Response({"restantes": len(cartas), "cartas": [carta(c, dias) for c in cartas[:CARTAS_POR_VEZ]]})


class EscolhaEntrada(serializers.Serializer):
    lugar_id = serializers.IntegerField()
    quer = serializers.BooleanField()


class EscolhasView(APIView):
    """POST {lugar_id, quer}: guarda (ou troca) a escolha de uma carta. Só lugares do baralho da viagem."""

    def post(self, request, pk):
        viagem = get_object_or_404(viagens_da_pessoa(request.user), pk=pk)
        entrada = EscolhaEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        lugar_id = entrada.validated_data["lugar_id"]
        ja = viagem.escolhas.filter(lugar_id=lugar_id).exists()
        if not ja and lugar_id not in {l.id for l in candidatos(viagem)}:
            return Response({"lugar_id": ["Esse lugar não está no baralho desta viagem."]},
                            status=status.HTTP_400_BAD_REQUEST)
        Escolha.objects.update_or_create(viagem=viagem, lugar_id=lugar_id,
                                         defaults={"quer": entrada.validated_data["quer"]})
        if entrada.validated_data["quer"]:
            # já põe na fila do ingresso: quando o roteiro sair, o valor costuma estar lá
            pedir_ingressos(Lugar.objects.filter(id=lugar_id))
        return Response(resumo(viagem))


class EscolhaView(APIView):
    """DELETE: desfaz a escolha; a carta volta para o baralho."""

    def delete(self, request, pk, lugar_id):
        viagem = get_object_or_404(viagens_da_pessoa(request.user), pk=pk)
        viagem.escolhas.filter(lugar_id=lugar_id).delete()
        return Response(resumo(viagem))


class RoteiroDaViagemView(APIView):
    """POST: monta os roteiros dos dias com os lugares que a pessoa quis."""

    def post(self, request, pk):
        viagem = get_object_or_404(viagens_da_pessoa(request.user), pk=pk)
        if not viagem.escolhas.filter(quer=True).exists():
            return Response({"detail": "Marque pelo menos um lugar que você quer conhecer."},
                            status=status.HTTP_400_BAD_REQUEST)
        roteiros, sobras = montar(viagem)
        dados = resumo(viagem)
        dados["sobras"] = [{"id": l.id, "nome": l.nome} for l in sobras]
        return Response(dados)
