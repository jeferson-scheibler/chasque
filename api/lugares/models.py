from django.contrib.gis.db import models


class Tag(models.Model):
    """Motivo pelo qual alguem gosta de um lugar. Base do perfil de gosto."""

    class Grupo(models.TextChoices):
        AMBIENTE = "ambiente", "Ambiente"
        PRECO = "preco", "Preço"
        COMIDA = "comida", "Comida e bebida"
        SERVICO = "servico", "Serviço"
        EXPERIENCIA = "experiencia", "Experiência"

    slug = models.SlugField(max_length=40, unique=True)
    nome = models.CharField(max_length=60)
    grupo = models.CharField(max_length=20, choices=Grupo.choices)

    class Meta:
        ordering = ["grupo", "nome"]

    def __str__(self):
        return self.nome


class Cidade(models.Model):
    """Sede de município (admin_centre da relação do município no OSM). Serve para lugar criado sem posição exata."""

    nome = models.CharField(max_length=120)
    ponto = models.PointField(geography=True, srid=4326)
    id_externo = models.CharField(max_length=80, unique=True)
    codigo_ibge = models.CharField("código IBGE", max_length=7, blank=True, db_index=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Lugar(models.Model):
    class Fonte(models.TextChoices):
        OSM = "osm", "OpenStreetMap"
        OVERTURE = "overture", "Overture Maps"
        USUARIO = "usuario", "Usuário"
        NEGOCIO = "negocio", "Negócio"

    nome = models.CharField(max_length=200)
    endereco = models.CharField(max_length=300, blank=True)
    # geography=True: distancias em metros, sem conversao de projecao.
    ponto = models.PointField(geography=True, srid=4326)
    categoria = models.CharField(max_length=60, blank=True, db_index=True)
    fonte = models.CharField(max_length=20, choices=Fonte.choices)
    id_externo = models.CharField(
        max_length=80,
        blank=True,
        help_text="Id na fonte de origem (ex.: node/123 no OSM). Do Google, so o place ID.",
    )
    cidade = models.CharField(max_length=120, blank=True)
    # opening_hours do OSM, como veio (ex.: "Mo-Fr 08:00-18:00; Sa 09:00-13:00"). Vazio = não se sabe.
    horario = models.CharField(max_length=300, blank=True)
    telefone = models.CharField(max_length=60, blank=True)
    # capacity (ou seats) do OSM: quantas pessoas cabem. Quase nunca vem preenchido.
    capacidade = models.PositiveIntegerField(null=True, blank=True)
    # True quando a posição é só o centro da cidade (lugar criado sem localização exata).
    aproximado = models.BooleanField(default=False)
    verificado = models.BooleanField(default=False)
    tags = models.ManyToManyField(Tag, blank=True, related_name="lugares")
    criado_por = models.ForeignKey(
        "contas.Usuario", null=True, blank=True, on_delete=models.SET_NULL, related_name="lugares_criados"
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "lugares"
        constraints = [
            models.UniqueConstraint(
                fields=["fonte", "id_externo"],
                condition=~models.Q(id_externo=""),
                name="lugar_unico_por_fonte",
            )
        ]

    def __str__(self):
        return self.nome


class MotivoComunidade(models.Model):
    """Motivo que pessoas marcaram em visitas bem avaliadas (4 ou 5 sóis) a este lugar.

    Só existe a partir de settings.MOTIVOS_MIN_PESSOAS pessoas diferentes, e guarda só a contagem:
    ninguém consegue saber quem marcou. Recalculado por registros.comunidade a cada visita.
    """

    lugar = models.ForeignKey(Lugar, on_delete=models.CASCADE, related_name="motivos_comunidade")
    tag = models.ForeignKey(Tag, on_delete=models.CASCADE, related_name="+")
    pessoas = models.PositiveIntegerField()
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "motivo da comunidade"
        verbose_name_plural = "motivos da comunidade"
        constraints = [models.UniqueConstraint(fields=["lugar", "tag"], name="motivo_comunidade_unico")]

    def __str__(self):
        return f"{self.lugar}: {self.tag} ({self.pessoas})"


class Ingresso(models.Model):
    """Se o lugar cobra entrada, quanto e onde comprar (lugares/ingressos.py). É do lugar, não da pessoa: uma
    leitura serve para todo mundo. Vem do OpenStreetMap e do texto do site oficial; nada é procurado na internet."""

    class Estado(models.TextChoices):
        PENDENTE = "pendente", "Na fila"
        PRONTO = "pronto", "Lido"
        FALHOU = "falhou", "Não deu para ler"

    class Cobra(models.TextChoices):
        SIM = "sim", "Cobra entrada"
        NAO = "nao", "Entrada gratuita"

    lugar = models.OneToOneField(Lugar, on_delete=models.CASCADE, related_name="ingresso")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDENTE, db_index=True)
    cobra = models.CharField(max_length=3, choices=Cobra.choices, blank=True, help_text="Vazio: ninguém diz.")
    preco = models.CharField(max_length=160, blank=True, help_text="Como o site escreve, ex.: R$ 120 adulto.")
    trecho = models.CharField(max_length=300, blank=True, help_text="Pedaço do site onde está o preço: a prova.")
    link_compra = models.URLField(max_length=600, blank=True)
    site = models.URLField(max_length=600, blank=True)
    fonte = models.CharField(max_length=4, blank=True, help_text="osm ou site: de onde veio cobra/preço.")
    conferido_em = models.DateTimeField(null=True, blank=True)
    tentativas = models.PositiveSmallIntegerField(default=0)
    erro = models.CharField(max_length=200, blank=True)
    modelo = models.CharField(max_length=60, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Ingresso de {self.lugar} ({self.estado})"
