"""Processamento da confirmação de pagamento (webhook e reconciliação).

Regras:
- Confirmação só a partir de notificação autenticada (webhook) ou de
  consulta à API do PagBank (reconciliação) — nunca do retorno do navegador.
- Idempotente: pagamento já pago responde "ja_processado".
- Pagamento que chega depois da expiração/cancelamento, com valor
  divergente ou com o horário já revendido NÃO confirma por cima: vai para
  TRATAMENTO_MANUAL (reembolso ou reagendamento manual) e avisa o
  profissional, sem derrubar o agendamento válido de outro cliente.
"""

import logging
from decimal import Decimal

from django.conf import settings
from django.core.mail import mail_admins
from django.db import transaction
from django.utils import timezone

from ..models import ItemAgendamento, Pagamento, Pedido
from .agenda import verificar_horario_disponivel
from .pix import sanitizar_payload

logger = logging.getLogger(__name__)


def _avisar_tratamento_manual(pagamento: Pagamento, motivo: str) -> None:
    logger.warning(
        "Pagamento %s em tratamento manual: %s (pedido %s)",
        pagamento.gateway_id,
        motivo,
        pagamento.pedido.codigo_unico,
    )
    if getattr(settings, "ADMINS", None):
        mail_admins(
            subject="[Marcone Montini] Pix recebido requer tratamento manual",
            message=(
                f"Motivo: {motivo}\n"
                f"Pedido: {pagamento.pedido.codigo_unico}\n"
                f"Cliente: {pagamento.pedido.cliente.nome_completo}\n"
                f"Valor cobrado: R$ {pagamento.valor}\n"
                "Confira no admin (Pagamentos > Tratamento manual) e "
                "reagende ou estorne pelo PagBank."
            ),
            fail_silently=True,
        )


def _marcar_tratamento_manual(pagamento, pedido, payload, motivo):
    pagamento.status = Pagamento.StatusPagamento.TRATAMENTO_MANUAL
    pagamento.pago_em = timezone.now()
    pagamento.payload_webhook = sanitizar_payload(payload)
    pagamento.save(update_fields=["status", "pago_em", "payload_webhook"])
    if pedido.status in (
        Pedido.StatusPedido.AGUARDANDO_PAGAMENTO,
        Pedido.StatusPedido.EXPIRADO,
        Pedido.StatusPedido.CANCELADO,
    ):
        pedido.status = Pedido.StatusPedido.PAGAMENTO_TARDIO
        pedido.save(update_fields=["status"])
    # Itens não confirmados não podem continuar bloqueando a agenda.
    pedido.itens.filter(
        status=ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO
    ).update(status=ItemAgendamento.StatusItem.CANCELADO)
    _avisar_tratamento_manual(pagamento, motivo)
    return "tratamento_manual"


@transaction.atomic
def processar_pagamento_confirmado(
    pagamento_id: int,
    payload: dict,
    valor_pago_centavos: int | None = None,
) -> str:
    """Confirma (ou desvia para tratamento manual) um Pix pago.

    Retorna: "confirmado", "ja_processado" ou "tratamento_manual".
    Deve ser chamado já com a autenticidade conferida (assinatura do
    webhook ou consulta à API).
    """
    pagamento = (
        Pagamento.objects.select_for_update()
        .select_related("pedido", "pedido__cliente")
        .get(pk=pagamento_id)
    )
    pedido = pagamento.pedido

    if pagamento.status == Pagamento.StatusPagamento.PAGO:
        return "ja_processado"
    if pagamento.status == Pagamento.StatusPagamento.TRATAMENTO_MANUAL:
        return "ja_processado"

    esperado_centavos = int(
        (pagamento.valor * Decimal("100")).to_integral_value()
    )
    if valor_pago_centavos is not None and valor_pago_centavos != esperado_centavos:
        return _marcar_tratamento_manual(
            pagamento,
            pedido,
            payload,
            f"valor pago ({valor_pago_centavos} centavos) difere do "
            f"cobrado ({esperado_centavos} centavos)",
        )

    if pedido.status in (
        Pedido.StatusPedido.EXPIRADO,
        Pedido.StatusPedido.CANCELADO,
        Pedido.StatusPedido.PAGAMENTO_TARDIO,
    ) or pedido.esta_expirado:
        return _marcar_tratamento_manual(
            pagamento,
            pedido,
            payload,
            "Pix pago após a expiração/cancelamento da reserva; o horário "
            "pode já ter sido revendido",
        )

    # Reverifica cada horário ignorando os itens do próprio pedido: se
    # outro cliente confirmou no meio do caminho, não confirma por cima.
    itens = list(pedido.itens.select_related("servico"))
    for item in itens:
        disponivel, _ = verificar_horario_disponivel(
            data_hora_inicio=item.data_hora_inicio,
            duracao_minutos=item.servico.duracao_minutos,
            ignorar_pedido_id=pedido.pk,
        )
        if not disponivel:
            return _marcar_tratamento_manual(
                pagamento,
                pedido,
                payload,
                "horário já ocupado por outro agendamento confirmado",
            )

    pagamento.status = Pagamento.StatusPagamento.PAGO
    pagamento.pago_em = timezone.now()
    pagamento.payload_webhook = sanitizar_payload(payload)
    pagamento.save(update_fields=["status", "pago_em", "payload_webhook"])

    pedido.status = Pedido.StatusPedido.PAGO_PARCIAL
    pedido.save(update_fields=["status"])
    pedido.itens.filter(
        status=ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO
    ).update(status=ItemAgendamento.StatusItem.CONFIRMADO)
    return "confirmado"
