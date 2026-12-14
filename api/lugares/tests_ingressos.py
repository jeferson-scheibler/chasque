from datetime import timedelta
from unittest import mock

from django.contrib.gis.geos import Point
from django.test import TestCase
from django.utils import timezone

from salvos.ia import ErroIA, IAIndisponivel

from . import ingressos, web
from .models import Ingresso, Lugar

PAGINA = """Parque das Águas
Horários: todos os dias, 9h às 17h
Ingressos
Adulto: R$ 95,00
Criança: R$ 47,50"""
LINKS = [("Comprar ingresso", "https://loja.parque.com.br/ingresso"), ("Contato", "https://parque.com.br/contato")]


class ClienteFalso:
    modelo = "falso"

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []

    def gerar_json(self, instrucao, texto, esquema):
        self.pedidos.append(texto)
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


def resposta(cobra="sim", preco="R$ 95,00 adulto", trecho="Adulto: R$ 95,00", link="https://loja.parque.com.br/ingresso"):
    return {"cobra_entrada": cobra, "preco": preco, "trecho": trecho, "link_compra": link}


class Base(TestCase):
    def setUp(self):
        self.n = 0
        self.parque = self.lugar("Parque das Águas", "tourism=theme_park")
        self.osm = mock.patch.object(ingressos, "etiquetas_do_osm", return_value={"website": "parque.com.br"})
        self.site = mock.patch.object(ingressos.web, "pagina", return_value=("https://parque.com.br/", PAGINA, LINKS))
        self.etiquetas = self.osm.start()
        self.pagina = self.site.start()
        self.addCleanup(mock.patch.stopall)

    def lugar(self, nome, categoria):
        self.n += 1
        return Lugar.objects.create(nome=nome, categoria=categoria, cidade="Canela", fonte="osm",
                                    id_externo=f"node/{self.n}", ponto=Point(-50.8, -29.3))

    def ler(self, cliente):
        ingressos.pedir([self.parque])
        ingressos.processar(cliente)
        return Ingresso.objects.get(lugar=self.parque)


class FilaTests(Base):
    def test_so_passeio_entra_e_vencido_volta_para_a_fila(self):
        restaurante = self.lugar("Cantina", "amenity=restaurant")
        ingressos.pedir([self.parque, restaurante])
        self.assertEqual(list(Ingresso.objects.values_list("lugar__nome", "estado")), [("Parque das Águas", "pendente")])

        Ingresso.objects.update(estado="pronto", conferido_em=timezone.now() - timedelta(days=5))
        ingressos.pedir([self.parque])
        self.assertEqual(Ingresso.objects.get().estado, "pronto")  # lido há pouco: não lê de novo
        Ingresso.objects.update(conferido_em=timezone.now() - timedelta(days=31))
        ingressos.pedir([self.parque])
        self.assertEqual(Ingresso.objects.get().estado, "pendente")


class LeituraTests(Base):
    def test_preco_trecho_e_link_do_site(self):
        cliente = ClienteFalso(resposta())
        ingresso = self.ler(cliente)
        self.assertEqual((ingresso.estado, ingresso.cobra, ingresso.fonte), ("pronto", "sim", "site"))
        self.assertEqual(ingresso.preco, "R$ 95,00 adulto")
        self.assertEqual(ingresso.link_compra, "https://loja.parque.com.br/ingresso")
        self.assertEqual(ingresso.site, "https://parque.com.br")
        self.assertIsNotNone(ingresso.conferido_em)
        self.assertIn("https://loja.parque.com.br/ingresso", cliente.pedidos[0])  # o link vai na lista
        self.assertNotIn("parque.com.br/contato", cliente.pedidos[0])  # link sem pista de ingresso não vai

    def test_valor_inventado_e_descartado(self):
        ingresso = self.ler(ClienteFalso(resposta(preco="R$ 80 adulto", trecho="Adulto: R$ 80,00")))
        self.assertEqual(ingresso.preco, "")  # o trecho não está na página
        self.assertEqual(ingresso.cobra, "sim")  # mas o link de compra está: vende ingresso
        ingresso = self.ler_de_novo(ClienteFalso(resposta(preco="R$ 120", link="https://outro.com/compra")))
        self.assertEqual((ingresso.preco, ingresso.link_compra), ("", ""))  # 120 não está no trecho; link não está na página

    def ler_de_novo(self, cliente):
        Ingresso.objects.update(estado="pendente")
        ingressos.processar(cliente)
        return Ingresso.objects.get(lugar=self.parque)

    def test_gratuito_so_com_o_trecho_dizendo(self):
        self.pagina.return_value = ("https://parque.com.br/", "Visitação\nEntrada gratuita todos os dias", [])
        ingresso = self.ler(ClienteFalso(resposta(cobra="nao", preco="", trecho="Entrada gratuita todos os dias", link="")))
        self.assertEqual((ingresso.cobra, ingresso.fonte), ("nao", "site"))

    def test_sem_site_fica_o_que_o_mapa_diz(self):
        self.etiquetas.return_value = {"fee": "yes", "charge": "R$ 30"}
        cliente = ClienteFalso()
        ingresso = self.ler(cliente)
        self.assertEqual((ingresso.cobra, ingresso.preco, ingresso.fonte, ingresso.site), ("sim", "R$ 30", "osm", ""))
        self.assertEqual(cliente.pedidos, [])

    def test_site_fora_do_ar_nao_e_erro(self):
        self.etiquetas.return_value = {"website": "parque.com.br", "fee": "yes"}
        self.pagina.side_effect = web.PaginaIndisponivel("HTTP 500")
        ingresso = self.ler(ClienteFalso())
        self.assertEqual((ingresso.estado, ingresso.cobra, ingresso.fonte), ("pronto", "sim", "osm"))
        self.assertEqual(ingresso.erro, "site: HTTP 500")

    def test_sem_preco_na_inicial_le_a_pagina_de_valores(self):
        inicial = ("https://parque.com.br/", "Bem-vindo ao parque", [("Valores e horários", "https://parque.com.br/valores"),
                                                                    ("Blog", "https://parque.com.br/blog")])
        self.pagina.side_effect = [inicial, ("https://parque.com.br/valores", PAGINA, LINKS)]
        ingresso = self.ler(ClienteFalso(resposta()))
        self.assertEqual(self.pagina.call_args_list[1].args, ("https://parque.com.br/valores",))
        self.assertEqual(ingresso.preco, "R$ 95,00 adulto")

    def test_sem_chave_le_so_o_mapa(self):
        self.etiquetas.return_value = {"website": "parque.com.br", "fee": "yes"}
        ingresso = self.ler(None)
        self.assertEqual((ingresso.cobra, ingresso.fonte, ingresso.site), ("sim", "osm", "https://parque.com.br"))
        self.pagina.assert_not_called()


class LoteTests(Base):
    def test_ia_fora_para_o_lote_sem_gastar_tentativas(self):
        outro = self.lugar("Museu", "tourism=museum")
        ingressos.pedir([self.parque, outro])
        self.assertEqual(ingressos.processar(ClienteFalso(IAIndisponivel("503"))), 0)
        self.assertEqual(list(Ingresso.objects.values_list("estado", "tentativas")), [("pendente", 0)] * 2)

    def test_resposta_ruim_conta_tentativa_ate_falhar(self):
        ingressos.pedir([self.parque])
        for _ in range(ingressos.MAX_TENTATIVAS):
            ingressos.processar(ClienteFalso(ErroIA("JSON inválido")))
        ingresso = Ingresso.objects.get()
        self.assertEqual((ingresso.estado, ingresso.tentativas), ("falhou", 3))

    def test_mapa_fora_para_o_lote(self):
        self.etiquetas.side_effect = ingressos.OsmIndisponivel("HTTP 503")
        ingressos.pedir([self.parque])
        self.assertEqual(ingressos.processar(ClienteFalso()), 0)
        self.assertEqual(Ingresso.objects.get().estado, "pendente")


class WebTests(TestCase):
    def test_so_http_e_https_nas_portas_padrao(self):
        self.assertEqual(web.normalizar("parque.com.br"), "https://parque.com.br")
        for ruim in ["ftp://parque.com.br", "https://parque.com.br:8080/", "http://user:x@parque.com.br", "file:///etc/passwd"]:
            with self.assertRaises(web.PaginaIndisponivel, msg=ruim):
                web.normalizar(ruim)

    def test_endereco_interno_e_recusado(self):
        for ip in ["10.0.0.5", "127.0.0.1", "169.254.169.254", "192.168.0.1"]:
            with mock.patch("socket.getaddrinfo", return_value=[(None, None, None, None, (ip, 443))]):
                with self.assertRaises(web.PaginaIndisponivel, msg=ip):
                    web._get("https://parque.com.br/")

    def test_texto_visivel_e_links_absolutos(self):
        leitor = web._Leitor("https://parque.com.br/a/")
        leitor.feed('<html><head><title>x</title><script>var preco="R$ 1"</script></head><body>'
                    '<h1>Parque</h1><p>Adulto: R$&nbsp;95</p><a href="ingressos">Comprar <b>ingresso</b></a>'
                    '<a href="#topo">Topo</a></body></html>')
        self.assertEqual(leitor.texto(), "Parque\nAdulto: R$ 95\nComprar ingresso Topo")
        self.assertEqual(leitor.links, [("Comprar ingresso", "https://parque.com.br/a/ingressos")])
