from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Usuário customizado para clientes e profissional (Marcone)."""

    class TipoUsuario(models.TextChoices):
        CLIENTE = "CLIENTE", "Cliente"
        PROFISSIONAL = "PROFISSIONAL", "Profissional"

    nome_completo = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    telefone = models.CharField(max_length=20, help_text="WhatsApp com DDD.")
    cpf = models.CharField(
        max_length=14,
        unique=True,
        null=True,
        blank=True,
        help_text="Necessário para emissão de cobrança Pix em alguns gateways.",
    )
    data_nascimento = models.DateField(null=True, blank=True)
    tipo = models.CharField(
        max_length=15,
        choices=TipoUsuario.choices,
        default=TipoUsuario.CLIENTE,
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    # ID do cliente no Asaas, reaproveitado nas cobranças do sinal.
    asaas_customer_id = models.CharField(
        max_length=60,
        blank=True,
        help_text="ID do cliente no Asaas (reaproveitado nas cobranças).",
    )
    # LGPD: registro do consentimento dado no cadastro (dados pessoais/CPF).
    consentimento_dados_em = models.DateTimeField(null=True, blank=True)
    consentimento_dados_versao = models.CharField(max_length=20, blank=True)
    # Aceite dos Termos de Uso no cadastro (data + versão aceita).
    aceite_termos_em = models.DateTimeField(null=True, blank=True)
    aceite_termos_versao = models.CharField(max_length=20, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username", "nome_completo"]

    class Meta:
        verbose_name = "Usuário"
        verbose_name_plural = "Usuários"
        ordering = ["nome_completo"]

    @property
    def eh_profissional(self) -> bool:
        return self.tipo == self.TipoUsuario.PROFISSIONAL or self.is_superuser

    def __str__(self):
        return f"{self.nome_completo} ({self.get_tipo_display()})"


class FichaAnamnese(models.Model):
    """Ficha rápida de contraindicações e saúde do cliente."""

    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        related_name="ficha_anamnese",
    )
    gestante = models.BooleanField(default=False)
    hipertenso = models.BooleanField(default=False)
    possui_lesao_ou_protese = models.BooleanField(default=False)
    descricao_lesao_ou_protese = models.TextField(blank=True)
    alergia_oleos_ou_cremes = models.BooleanField(default=False)
    descricao_alergias = models.TextField(blank=True)
    problemas_circulatorios = models.BooleanField(default=False)
    observacoes_gerais = models.TextField(blank=True)
    # LGPD: dado de saúde é sensível; consentimento específico e datado.
    consentimento_em = models.DateTimeField(null=True, blank=True)
    consentimento_versao = models.CharField(max_length=20, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Ficha de Anamnese"
        verbose_name_plural = "Fichas de Anamnese"

    def __str__(self):
        return f"Anamnese de {self.usuario.nome_completo}"