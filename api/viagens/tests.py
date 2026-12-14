from datetime import date, timedelta

from django.contrib.gis.geos import Point
from django.core.cache import cache
from rest_framework.test import APITestCase

from agenda.models import Agenda, Roteiro
from agenda.planejar import atualizar_roteiros
from contas.models import Usuario
from lugares.models import Cidade, Lugar

from .models import Viagem


def proximo_sabado():
    hoje = date.today()
    return hoje + timedelta(days=(5 - hoje.weekday()) % 7 or 7)


class Base(APITestCase):
    def setUp(self):
        cache.clear()
        self.ana = Usuario.objects.create_user(email="ana@exemplo.com", password="x" * 12, nome="Ana",
                                               cidade_base="Lajeado")
        self.bia = Usuario.objects.create_user(email="bia@exemplo.com", password="x" * 12, nome="Bia")
        self.client.force_authenticate(self.ana)
        self.gramado = Cidade.objects.create(nome="Gramado", ponto=Point(-50.874, -29.379), id_externo="r/1")
        self.canela = Cidade.objects.create(nome="Canela", ponto=Point(-50.812, -29.365), id_externo="r/2")
        self.vazia = Cidade.objects.create(nome="Linha Nova", ponto=Point(-51.20, -29.46), id_externo="r/3")
        self.longe = Cidade.objects.create(nome="Porto Alegre", ponto=Point(-51.23, -30.03), id_externo="r/4")
        Cidade.objects.create(nome="Lajeado", ponto=Point(-51.96, -29.46), id_externo="r/5")
        self.n = 0
        self.sabado = proximo_sabado()

    def lugar(self, nome, categoria, cidade="Gramado", dx=0.0, horario=""):
        self.n += 1
        base = self.gramado if cidade == "Gramado" else self.canela
        return Lugar.objects.create(nome=nome, categoria=categoria, cidade=cidade, horario=horario, fonte="osm",
                                    id_externo=f"node/{self.n}", ponto=Point(base.ponto.x + dx, base.ponto.y))

    def viagem(self, dias=1, cidades=None):
        r = self.client.post("/api/viagens/", {
            "cidade_base": self.gramado.id, "cidades": cidades or [self.gramado.id, self.canela.id],
            "inicio": self.sabado.isoformat(), "dias": dias,
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data["id"]

    def cartas(self, viagem_id):
        return self.client.get(f"/api/viagens/{viagem_id}/baralho/").data

    def quero(self, viagem_id, *lugares, quer=True):
        for lugar in lugares:
            r = self.client.post(f"/api/viagens/{viagem_id}/escolhas/", {"lugar_id": lugar.id, "quer": quer},
                                 format="json")
            self.assertEqual(r.status_code, 200, r.data)
        return r


class CidadesTests(Base):
    def test_base_primeiro_e_so_cidades_com_lugares_no_raio(self):
        for i in range(3):
            self.lugar(f"Atração {i}", "tourism=attraction", cidade="Canela")
        self.lugar("Hotel", "tourism=hotel", cidade="Canela")
        r = self.client.get(f"/api/viagens/cidades/?base={self.gramado.id}")
        self.assertEqual([c["nome"] for c in r.data], ["Gramado", "Canela"])
        self.assertEqual(r.data[1]["lugares"], 3)  # hotel não conta
        self.assertEqual(r.data[1]["km"], 6)


class ViagemTests(Base):
    def test_valida_dias_data_e_cidades(self):
        ruim = {"cidade_base": self.gramado.id, "cidades": [], "inicio": self.sabado.isoformat(), "dias": 4}
        r = self.client.post("/api/viagens/", ruim, format="json")
        self.assertEqual(set(r.data), {"cidades", "dias"})
        ruim.update(cidades=[self.canela.id], dias=2, inicio=(date.today() - timedelta(days=1)).isoformat())
        self.assertIn("inicio", self.client.post("/api/viagens/", ruim, format="json").data)

    def test_viagem_atual_inclui_a_base_e_e_so_da_pessoa(self):
        vid = self.viagem(cidades=[self.canela.id])
        atual = self.client.get("/api/viagens/").data
        self.assertEqual(atual["id"], vid)
        self.assertEqual([c["nome"] for c in atual["cidades"]], ["Gramado", "Canela"])  # onde fica, primeiro
        self.client.force_authenticate(self.bia)
        self.assertIsNone(self.client.get("/api/viagens/").data)
        self.assertEqual(self.client.get(f"/api/viagens/{vid}/baralho/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/viagens/{vid}/").status_code, 404)


class BaralhoTests(Base):
    def test_sem_hospedagem_repetido_nem_fechado_na_viagem(self):
        self.lugar("Hotel Serra", "tourism=hotel")
        self.lugar("Mirante dos Paredões", "tourism=viewpoint", dx=0.001, horario="Sa 08:00-18:00")
        self.lugar("Mirante dos Paredoes", "tourism=viewpoint", dx=0.002)  # mesmo lugar, repetido no OSM
        self.lugar("Museu", "tourism=museum", horario="Mo-Fr 09:00-18:00")  # fechado no sábado
        self.lugar("Café Colonial", "amenity=cafe", cidade="Canela")
        Lugar.objects.create(nome="Fora", categoria="tourism=attraction", cidade="Nova Petrópolis", fonte="osm",
                             id_externo="node/99", ponto=Point(-51.11, -29.37))
        vid = self.viagem()
        nomes = [c["lugar"]["nome"] for c in self.cartas(vid)["cartas"]]
        self.assertEqual(sorted(nomes), ["Café Colonial", "Mirante dos Paredões"])  # ficou o que tem horário

    def test_escolher_tira_do_baralho_e_desfazer_devolve(self):
        mirante = self.lugar("Mirante", "tourism=viewpoint")
        cafe = self.lugar("Café", "amenity=cafe")
        vid = self.viagem()
        r = self.quero(vid, mirante)
        self.assertEqual([q["nome"] for q in r.data["quero"]], ["Mirante"])
        self.quero(vid, cafe, quer=False)
        self.assertEqual(self.cartas(vid)["restantes"], 0)
        r = self.client.delete(f"/api/viagens/{vid}/escolhas/{cafe.id}/")
        self.assertEqual(r.data["pulados"], 0)
        self.assertEqual([c["lugar"]["nome"] for c in self.cartas(vid)["cartas"]], ["Café"])

    def test_lugar_fora_do_baralho_e_recusado(self):
        hotel = self.lugar("Hotel", "tourism=hotel")
        vid = self.viagem()
        r = self.client.post(f"/api/viagens/{vid}/escolhas/", {"lugar_id": hotel.id, "quer": True}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_nao_repete_categoria_em_seguida(self):
        for i in range(3):
            self.lugar(f"Mirante {i}", "tourism=viewpoint", dx=i * 0.01)
        self.lugar("Museu", "tourism=museum")
        vid = self.viagem()
        categorias = [c["lugar"]["categoria"] for c in self.cartas(vid)["cartas"]]
        self.assertNotEqual(categorias[0], categorias[1])


class RoteiroTests(Base):
    def test_um_dia_na_ordem_com_restaurante_sugerido_na_janta(self):
        cafe = self.lugar("Café da Manhã", "amenity=cafe")
        mirante = self.lugar("Mirante", "tourism=viewpoint", dx=0.002)
        almoco = self.lugar("Churrascaria", "amenity=restaurant", dx=0.003)
        self.lugar("Cantina", "amenity=restaurant", dx=0.004)  # fica para a sugestão
        vid = self.viagem()
        self.quero(vid, cafe, mirante, almoco)
        r = self.client.post(f"/api/viagens/{vid}/roteiro/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["sobras"], [])
        roteiro = Roteiro.objects.get(id=r.data["roteiros"][0]["id"])
        paradas = [(p.momento, p.lugar.nome, p.salvo) for p in roteiro.paradas.select_related("lugar")]
        self.assertEqual(paradas, [("manha", "Café da Manhã", True), ("almoco", "Churrascaria", True),
                                   ("tarde", "Mirante", True), ("noite", "Cantina", False)])
        self.assertIsNotNone(roteiro.notificado_em)  # quem montou foi a pessoa: sem aviso

        dados = self.client.get(f"/api/roteiros/{roteiro.id}/").data
        self.assertEqual(dados["plano"], {"id": vid, "dias": [{"id": roteiro.id, "dia": self.sabado}]})

    def test_o_dia_comeca_pela_ponta_que_encurta_o_caminho(self):
        longe = self.lugar("Café Longe", "amenity=cafe", dx=0.2)
        perto = self.lugar("Café Perto", "amenity=cafe")
        almoco = self.lugar("Restaurante Longe", "amenity=restaurant", dx=0.21)
        vid = self.viagem()
        self.quero(vid, longe, perto, almoco)
        r = self.client.post(f"/api/viagens/{vid}/roteiro/")
        nomes = [p.lugar.nome for p in Roteiro.objects.get(id=r.data["roteiros"][0]["id"]).paradas.all()]
        self.assertEqual(nomes[:3], ["Café Perto", "Café Longe", "Restaurante Longe"])

    def test_dois_dias_separados_por_cidade(self):
        g = [self.lugar(f"Gramado {i}", "tourism=attraction", dx=i * 0.002) for i in range(3)]
        c = [self.lugar(f"Canela {i}", "tourism=attraction", cidade="Canela", dx=i * 0.002) for i in range(3)]
        vid = self.viagem(dias=2)
        self.quero(vid, *g, *c)
        r = self.client.post(f"/api/viagens/{vid}/roteiro/")
        self.assertEqual(len(r.data["roteiros"]), 2)
        cidades = [{p.lugar.cidade for p in Roteiro.objects.get(id=d["id"]).paradas.filter(salvo=True)}
                   for d in r.data["roteiros"]]
        self.assertCountEqual(cidades, [{"Gramado"}, {"Canela"}])

    def test_o_que_nao_cabe_volta_como_sobra(self):
        passeios = [self.lugar(f"Atração {i}", "tourism=attraction", dx=i * 0.001) for i in range(7)]
        vid = self.viagem()
        self.quero(vid, *passeios)
        r = self.client.post(f"/api/viagens/{vid}/roteiro/")
        self.assertEqual(len(r.data["sobras"]), 1)  # 2 de manhã, 3 à tarde, 1 à noite

    def test_quero_poe_o_ingresso_na_fila_e_o_roteiro_mostra(self):
        from lugares.models import Ingresso

        parque = self.lugar("Parque", "tourism=theme_park")
        cafe = self.lugar("Café", "amenity=cafe")
        vid = self.viagem()
        self.quero(vid, parque, cafe)
        self.assertEqual(list(Ingresso.objects.values_list("lugar__nome", "estado")), [("Parque", "pendente")])
        Ingresso.objects.update(estado="pronto", cobra="sim", preco="R$ 95 adulto", fonte="site",
                                link_compra="https://loja.parque.com.br/", site="https://parque.com.br")
        r = self.client.post(f"/api/viagens/{vid}/roteiro/")
        paradas = self.client.get(f"/api/roteiros/{r.data['roteiros'][0]['id']}/").data["paradas"]
        por_nome = {p["lugar"]["nome"]: p["ingresso"] for p in paradas}
        self.assertEqual(por_nome["Parque"]["preco"], "R$ 95 adulto")
        self.assertEqual(por_nome["Parque"]["link_compra"], "https://loja.parque.com.br/")
        self.assertIsNone(por_nome["Café"])  # café não tem ingresso

    def test_sem_nada_marcado_nao_monta(self):
        vid = self.viagem()
        self.assertEqual(self.client.post(f"/api/viagens/{vid}/roteiro/").status_code, 400)

    def test_substitui_o_roteiro_da_agenda_e_a_agenda_nao_apaga(self):
        Agenda.objects.create(usuario=self.ana, url="https://x/a.ics", servico="x")
        antigo = Roteiro.objects.create(usuario=self.ana, dia=self.sabado, cidade="Lajeado")
        mirante = self.lugar("Mirante", "tourism=viewpoint")
        vid = self.viagem()
        self.quero(vid, mirante)
        r = self.client.post(f"/api/viagens/{vid}/roteiro/")
        self.assertFalse(Roteiro.objects.filter(id=antigo.id).exists())
        novo = r.data["roteiros"][0]["id"]
        # a pessoa pôs a viagem na agenda: o sábado deixou de estar livre, mas o roteiro da viagem fica
        atualizar_roteiros(self.ana, [], date.today())
        self.assertTrue(Roteiro.objects.filter(id=novo).exists())
        # montar de novo troca os dias da viagem, sem duplicar
        self.client.post(f"/api/viagens/{vid}/roteiro/")
        self.assertEqual(Roteiro.objects.filter(usuario=self.ana, dia=self.sabado).count(), 1)

    def test_apagar_a_viagem_apaga_os_roteiros(self):
        mirante = self.lugar("Mirante", "tourism=viewpoint")
        vid = self.viagem()
        self.quero(vid, mirante)
        self.client.post(f"/api/viagens/{vid}/roteiro/")
        self.assertEqual(self.client.delete(f"/api/viagens/{vid}/").status_code, 204)
        self.assertFalse(Roteiro.objects.filter(usuario=self.ana).exists())
        self.assertFalse(Viagem.objects.exists())
