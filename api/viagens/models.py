from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Viagem(models.Model):
    """Viagem que a pessoa monta: cidade base, cidades de interesse por perto e os dias. Os lugares saem do
    baralho (Escolha) e o roteiro de cada dia vira um agenda.Roteiro ligado a ela."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="viagens")
    cidade_base = models.ForeignKey("lugares.Cidade", on_delete=models.PROTECT, related_name="+")
    cidades = models.ManyToManyField("lugares.Cidade", related_name="+")
    inicio = models.DateField()
    dias = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(3)])
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criada_em"]

    def __str__(self):
        return f"Viagem de {self.usuario} para {self.cidade_base} em {self.inicio}"


class Escolha(models.Model):
    """O que a pessoa fez com uma carta do baralho: quer ir (arrastou para a direita) ou pulou."""

    viagem = models.ForeignKey(Viagem, on_delete=models.CASCADE, related_name="escolhas")
    lugar = models.ForeignKey("lugares.Lugar", on_delete=models.CASCADE, related_name="+")
    quer = models.BooleanField()
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["criada_em", "id"]
        constraints = [models.UniqueConstraint(fields=["viagem", "lugar"], name="escolha_unica")]
