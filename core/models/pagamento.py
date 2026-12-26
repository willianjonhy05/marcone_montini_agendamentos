from django.db import models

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
        help_text="ID da cobrança retornado pelo gateway (ex.: PagBank).",
    )
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=15,
        choices=StatusPagamento.choices,
        default=StatusPagamento.PENDENTE,
    )
    pix_copia_e_cola = models.TextField(blank=True)
    pix_qr_code_url = models.URLField(blank=True)
    payload_webhook = models.JSONField(null=True, blank=True)
    pago_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Pagamento"
        verbose_name_plural = "Pagamentos"
        ordering = ["-criado_em"]

    def __str__(self):
        return (
            f"{self.get_tipo_display()} - R$ {self.valor} "
            f"({self.get_status_display()})"
        )