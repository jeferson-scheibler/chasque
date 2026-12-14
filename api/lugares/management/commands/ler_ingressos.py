import time

from django.core.management.base import BaseCommand

from lugares.ingressos import processar
from django.conf import settings

from salvos import ia


class Command(BaseCommand):
    help = "Lê o ingresso (cobra? quanto? onde comprar?) dos lugares de passeio que estão na fila."

    def add_arguments(self, parser):
        parser.add_argument("--repetir", type=int, default=0, metavar="MINUTOS",
                            help="Fica rodando, uma vez a cada MINUTOS (para o container dos ingressos).")

    def handle(self, repetir, **_):
        while True:
            # sem chave do Gemini, lê só o que o OpenStreetMap diz (cobra? site?), sem abrir o site
            lidos = processar(ia.cliente_padrao(settings.GEMINI_MODELO_INGRESSOS))
            if lidos:
                self.stdout.write(f"{lidos} ingressos lidos.")
            if not repetir:
                return
            time.sleep(repetir * 60)
