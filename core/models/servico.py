from django.db import models
from django.utils.text import slugify

from ..validators import validar_imagem_upload


class CategoriaServico(models.Model):
    """Agrupa serviços (Relaxantes, Alívio de tensões, Head Spa, etc.)."""

    nome = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    ordem_exibicao = models.PositiveIntegerField(default=0)
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Categoria de Serviço"
        verbose_name_plural = "Categorias de Serviços"
        ordering = ["ordem_exibicao", "nome"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nome)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome


class Servico(models.Model):
    """Catálogo de massagens e terapias oferecidas pelo Marcone."""

    categoria = models.ForeignKey(
        CategoriaServico,
        on_delete=models.PROTECT,
        related_name="servicos",
    )
    nome = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    preco = models.DecimalField(max_digits=8, decimal_places=2)
    duracao_minutos = models.PositiveIntegerField(
        help_text="Duração real do atendimento em minutos."
    )
    descricao = models.TextField()
    imagem = models.ImageField(
        upload_to="servicos/", null=True, blank=True,
        validators=[validar_imagem_upload],
    )
    ativo = models.BooleanField(default=True)
    exibir_publicamente = models.BooleanField(
        default=True,
        help_text=(
            "Se desmarcado, o serviço não aparece na API pública, no catálogo "
            "online nem pode ser agendado pelo site (ex.: terapias quentes, "
            "que ficam só no catálogo do WhatsApp). Ligar aqui expõe."
        ),
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Serviço"
        verbose_name_plural = "Serviços"
        ordering = ["categoria__ordem_exibicao", "nome"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nome)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nome} - R$ {self.preco} ({self.duracao_minutos} min)"