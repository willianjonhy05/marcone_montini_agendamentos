import uuid
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db import models
from django.db.models import Q
from django.utils import timezone

from .configuracao import ConfiguracaoSistema
from .servico import Servico
from .usuario import Usuario


class Pedido(models.Model):
    """Agrupa um ou mais serviços escolhidos na mesma compra."""

    class StatusPedido(models.TextChoices):
        AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO", "Aguardando Pagamento"
        PAGO_PARCIAL = "PAGO_PARCIAL", "Sinal Pago (50%)"
        CONCLUIDO = "CONCLUIDO", "Pago Integral / Concluído"
        EXPIRADO = "EXPIRADO", "Expirado"
        CANCELADO = "CANCELADO", "Cancelado"
        PAGAMENTO_TARDIO = (
            "PAGAMENTO_TARDIO",
            "Pagamento tardio — tratamento manual",
        )

    codigo_unico = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        unique=True,
    )
    cliente = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="pedidos",
    )
    valor_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    valor_sinal = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="50% do valor total pago via Pix.",
    )
    status = models.CharField(
        max_length=25,
        choices=StatusPedido.choices,
        default=StatusPedido.AGUARDANDO_PAGAMENTO,
    )
    aceitou_termos = models.BooleanField(default=False)
    # Aceite dos Termos de Uso neste pedido (data + versão aceita).
    aceitou_termos_em = models.DateTimeField(null=True, blank=True)
    aceitou_termos_versao = models.CharField(max_length=20, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Pedido"
        verbose_name_plural = "Pedidos"
        ordering = ["-criado_em"]

    def save(self, *args, **kwargs):
        if not self.pk and not self.expira_em:
            config = ConfiguracaoSistema.obter()
            self.expira_em = timezone.now() + timedelta(
                minutes=config.tempo_expiracao_pix_minutos
            )
        super().save(*args, **kwargs)

    @property
    def valor_restante(self) -> Decimal:
        """Restante presencial (total - sinal), sem a taxa do Pix."""
        return (self.valor_total - self.valor_sinal).quantize(Decimal("0.01"))

    @property
    def esta_expirado(self) -> bool:
        return (
            self.status == self.StatusPedido.AGUARDANDO_PAGAMENTO
            and self.expira_em is not None
            and timezone.now() > self.expira_em
        )

    def recalcular_valores(self, salvar: bool = True):
        total = sum(
            (item.preco_no_momento for item in self.itens.all()),
            Decimal("0.00"),
        )
        self.valor_total = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        self.valor_sinal = (self.valor_total / Decimal("2")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if salvar:
            self.save(update_fields=["valor_total", "valor_sinal"])

    def __str__(self):
        return f"Pedido {str(self.codigo_unico)[:8]} - {self.cliente.nome_completo}"


class ItemAgendamento(models.Model):
    """Cada serviço agendado com sua data, hora e comprovante individual."""

    class StatusItem(models.TextChoices):
        AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO", "Aguardando Pagamento"
        CONFIRMADO = "CONFIRMADO", "Confirmado"
        EM_REAGENDAMENTO = "EM_REAGENDAMENTO", "Em Reagendamento"
        CONCLUIDO = "CONCLUIDO", "Concluído"
        NO_SHOW = "NO_SHOW", "Falta (No-Show - Crédito Disponível)"
        CANCELADO = "CANCELADO", "Cancelado"

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    servico = models.ForeignKey(
        Servico,
        on_delete=models.PROTECT,
        related_name="agendamentos",
    )
    data_hora_inicio = models.DateTimeField()
    data_hora_fim = models.DateTimeField(editable=False)
    preco_no_momento = models.DecimalField(max_digits=8, decimal_places=2)
    observacao_cliente = models.TextField(blank=True)
    status = models.CharField(
        max_length=25,
        choices=StatusItem.choices,
        default=StatusItem.AGUARDANDO_PAGAMENTO,
    )
    motivo_cancelamento = models.TextField(blank=True)
    cancelado_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Item de Agendamento"
        verbose_name_plural = "Itens de Agendamento"
        ordering = ["data_hora_inicio"]
        constraints = [
            # Trava no banco: dois itens ativos nunca começam no mesmo
            # instante. Sobreposições com inícios diferentes (e o buffer)
            # são barradas pela trava transacional + reverificação em
            # core.services.agenda.trava_agenda().
            models.UniqueConstraint(
                fields=["data_hora_inicio"],
                condition=Q(
                    status__in=[
                        "AGUARDANDO_PAGAMENTO",
                        "CONFIRMADO",
                        "EM_REAGENDAMENTO",
                    ]
                ),
                name="item_ativo_inicio_unico",
            )
        ]

    def save(self, *args, **kwargs):
        if self.preco_no_momento is None:
            self.preco_no_momento = self.servico.preco
        self.data_hora_fim = self.data_hora_inicio + timedelta(
            minutes=self.servico.duracao_minutos
        )
        super().save(*args, **kwargs)

    @property
    def pode_solicitar_reagendamento(self) -> bool:
        """
        Permite reagendamento pelo sistema se:
        - Faltar mais de 8h (ou o valor configurado) para o atendimento, OU
        - O cliente tiver tido NO_SHOW (pois mantém direito a reagendar o serviço).
        """
        if self.status == self.StatusItem.NO_SHOW:
            return True
        if self.status != self.StatusItem.CONFIRMADO:
            return False

        config = ConfiguracaoSistema.obter()
        limite = self.data_hora_inicio - timedelta(
            hours=config.antecedencia_minima_reagendamento_horas
        )
        return timezone.now() <= limite

    def __str__(self):
        return (
            f"{self.servico.nome} - {self.data_hora_inicio:%d/%m/%Y %H:%M} "
            f"({self.get_status_display()})"
        )


class SolicitacaoReagendamento(models.Model):
    """Histórico e fila de aprovação de pedidos de troca de horário."""

    class OrigemSolicitacao(models.TextChoices):
        CLIENTE = "CLIENTE", "Cliente"
        PROFISSIONAL = "PROFISSIONAL", "Profissional"

    class StatusSolicitacao(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        APROVADO = "APROVADO", "Aprovado"
        RECUSADO = "RECUSADO", "Recusado"

    item_agendamento = models.ForeignKey(
        ItemAgendamento,
        on_delete=models.CASCADE,
        related_name="solicitacoes_reagendamento",
    )
    solicitado_por = models.CharField(
        max_length=15,
        choices=OrigemSolicitacao.choices,
        default=OrigemSolicitacao.CLIENTE,
    )
    nova_data_hora_inicio = models.DateTimeField()
    nova_data_hora_fim = models.DateTimeField(editable=False)
    motivo = models.TextField(blank=True)
    status = models.CharField(
        max_length=15,
        choices=StatusSolicitacao.choices,
        default=StatusSolicitacao.PENDENTE,
    )
    resposta_profissional = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    resolvido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Solicitação de Reagendamento"
        verbose_name_plural = "Solicitações de Reagendamento"
        ordering = ["-criado_em"]

    def save(self, *args, **kwargs):
        duracao = self.item_agendamento.servico.duracao_minutos
        self.nova_data_hora_fim = self.nova_data_hora_inicio + timedelta(
            minutes=duracao
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"Reagendamento #{self.pk} - {self.item_agendamento.servico.nome} "
            f"({self.get_status_display()})"
        )