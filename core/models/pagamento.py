from django.db import models

from django.conf import settings

from .agendamento import Pedido


class Pagamento(models.Model):
    """Registra o sinal de 50% via Pix e a baixa dos 50% presenciais."""

    class TipoPagamento(models.TextChoices):
        SINAL_PIX = "SINAL_PIX", "Sinal 50% (Pix)"
        RESTANTE_PRESENCIAL = "RESTANTE_PRESENCIAL", "Restante 50% (Presencial)"

    class MetodoPresencial(models.TextChoices):
        PIX = "PIX", "Pix"
        DINHEIRO = "DINHEIRO", "Dinheiro"
        CARTAO_DEBITO = "CARTAO_DEBITO", "Cartão de Débito"
        CARTAO_CREDITO = "CARTAO_CREDITO", "Cartão de Crédito"

    class StatusPagamento(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        PAGO = "PAGO", "Pago"
        EXPIRADO = "EXPIRADO", "Expirado"
        ESTORNADO = "ESTORNADO", "Estornado"
        TRATAMENTO_MANUAL = (
            "TRATAMENTO_MANUAL",
            "Pago — tratamento manual (reembolso/reagendamento)",
        )

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="pagamentos",
    )
    tipo = models.CharField(max_length=25, choices=TipoPagamento.choices)
    metodo = models.CharField(
        max_length=20,
        choices=MetodoPresencial.choices,
        default=MetodoPresencial.PIX,
    )
    gateway_id = models.CharField(
        max_length=120,
        blank=True,
        help_text="ID da cobrança retornado pelo gateway (Asaas).",
    )
    # ``valor`` é o total cobrado no Pix (sinal + taxa repassada).
    # Os campos abaixo são o retrato da conta no momento da cobrança,
    # para a taxa configurada depois não reescrever o passado.
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    valor_sinal_liquido = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text="Sinal de 50% que o profissional recebe líquido.",
    )
    valor_taxa = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text="Taxa do Pix repassada ao cliente (cobrança - sinal).",
    )
    taxa_percentual_aplicada = models.DecimalField(
        max_digits=6, decimal_places=4, default=0
    )
    taxa_fixa_aplicada = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    status = models.CharField(
        max_length=25,
        choices=StatusPagamento.choices,
        default=StatusPagamento.PENDENTE,
    )
    pix_copia_e_cola = models.TextField(blank=True)
    # Data URI base64 da imagem do QR Code (encodedImage do Asaas).
    pix_qr_code_url = models.TextField(
        blank=True,
        help_text="Imagem do QR Code Pix (data URI base64 do Asaas).",
    )
    payload_webhook = models.JSONField(null=True, blank=True)
    pago_em = models.DateTimeField(null=True, blank=True)
    # Desfecho quando o pagamento cai em TRATAMENTO_MANUAL (painel).
    resolucao_manual = models.TextField(blank=True)
    resolvido_em = models.DateTimeField(null=True, blank=True)
    resolvido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pagamentos_resolvidos",
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["gateway_id"],
                condition=~models.Q(gateway_id=""),
                name="pagamento_gateway_id_unico",
            )
        ]
        verbose_name = "Pagamento"
        verbose_name_plural = "Pagamentos"
        ordering = ["-criado_em"]

    def __str__(self):
        return (
            f"{self.get_tipo_display()} - R$ {self.valor} "
            f"({self.get_status_display()})"
        )

class EventoWebhook(models.Model):
    """Registro de cada notificação recebida do gateway (auditoria).

    O payload é guardado sanitizado (sem CPF/e-mail/telefone do pagador).
    Serve para depurar webhook perdido/duplicado e provar o que chegou.
    """

    evento_id = models.CharField(
        max_length=120,
        blank=True,
        db_index=True,
        help_text="ID do evento no gateway (idempotência de reentrega).",
    )
    gateway_id = models.CharField(max_length=120, blank=True, db_index=True)
    autenticado = models.BooleanField(default=False)
    resultado = models.CharField(max_length=40, blank=True)
    payload = models.JSONField(null=True, blank=True)
    recebido_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Evento de Webhook"
        verbose_name_plural = "Eventos de Webhook"
        ordering = ["-recebido_em"]

    def __str__(self):
        return f"Webhook {self.gateway_id or '-'} ({self.resultado})"
