import re

from django.db import models

from ..validators import validar_imagem_upload


class ConfiguracaoSistema(models.Model):
    """Armazena parâmetros globais e dados institucionais do Marcone Montini."""

    # Regras de negócio
    tempo_expiracao_pix_minutos = models.PositiveIntegerField(
        default=15,
        help_text="Minutos que o horário fica reservado aguardando o Pix.",
    )
    buffer_higienizacao_minutos = models.PositiveIntegerField(
        default=15,
        help_text="Intervalo entre atendimentos para higienização.",
    )
    antecedencia_minima_reagendamento_horas = models.PositiveIntegerField(
        default=8,
        help_text=(
            "Horas mínimas de antecedência para o cliente pedir reagendamento "
            "pelo sistema."
        ),
    )

    # Dados do profissional / empresa (consumidos pela Landing Page)
    nome_profissional = models.CharField(
        max_length=120,
        default="Marcone Montini",
    )
    foto = models.ImageField(
        upload_to="profissional/",
        blank=True,
        validators=[validar_imagem_upload],
        null=True,
        help_text=(
            "Foto do profissional exibida na Landing Page e enviada na "
            "resposta da API /api/profissional/ (campo foto_url)."
        ),
    )
    biografia = models.TextField(
        blank=True,
        help_text="Biografia exibida na Landing Page.",
    )
    instagram_arroba = models.CharField(
        max_length=60,
        blank=True,
        help_text="Ex.: @marconemontini",
    )
    instagram_url = models.URLField(
        blank=True,
        help_text="Link completo do perfil no Instagram.",
    )
    whatsapp_contato = models.CharField(
        max_length=20,
        blank=True,
        help_text="Número com DDD (ex.: (86) 99999-9999).",
    )
    whatsapp_url = models.URLField(
        blank=True,
        help_text=(
            "Opcional. Se vazio, será gerado automaticamente a partir do número."
        ),
    )
    endereco = models.CharField(
        max_length=255,
        blank=True,
        help_text="Endereço completo do espaço de atendimento.",
    )
    google_maps_url = models.URLField(
        blank=True,
        help_text="Link do endereço no Google Maps.",
    )

    class Meta:
        verbose_name = "Configuração do Sistema"
        verbose_name_plural = "Configurações do Sistema"

    @property
    def link_whatsapp(self) -> str:
        if self.whatsapp_url:
            return self.whatsapp_url
        digitos = re.sub(r"\D", "", self.whatsapp_contato or "")
        if not digitos:
            return ""
        if not digitos.startswith("55"):
            digitos = f"55{digitos}"
        return f"https://wa.me/{digitos}"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def obter(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return (
            f"Configuração - {self.nome_profissional} "
            f"(Pix: {self.tempo_expiracao_pix_minutos}min)"
        )