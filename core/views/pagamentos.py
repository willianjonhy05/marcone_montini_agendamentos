import json

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from core.models import ItemAgendamento, Pagamento, Pedido


@csrf_exempt
@require_POST
def webhook_pagbank(request):
    """Recebe notificações de pagamento do PagBank."""
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"erro": "JSON inválido"}, status=400)

    order_id = payload.get("id")
    if not order_id:
        return JsonResponse({"erro": "ID do pedido ausente"}, status=400)

    charges = payload.get("charges") or []
    pago = any(charge.get("status") == "PAID" for charge in charges)

    if not pago:
        return JsonResponse({"status": "ignorado"}, status=200)

    with transaction.atomic():
        pagamento = (
            Pagamento.objects.select_for_update()
            .select_related("pedido")
            .filter(gateway_id=order_id)
            .first()
        )
        if not pagamento:
            return JsonResponse({"erro": "Pagamento não encontrado"}, status=404)

        # Idempotência: se já foi processado antes, apenas responde 200 OK
        if pagamento.status == Pagamento.StatusPagamento.PAGO:
            return JsonResponse({"status": "ja_processado"}, status=200)

        pagamento.status = Pagamento.StatusPagamento.PAGO
        pagamento.pago_em = timezone.now()
        pagamento.payload_webhook = payload
        pagamento.save(update_fields=["status", "pago_em", "payload_webhook"])

        pedido = pagamento.pedido
        pedido.status = Pedido.StatusPedido.PAGO_PARCIAL
        pedido.save(update_fields=["status"])

        pedido.itens.filter(
            status=ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO
        ).update(status=ItemAgendamento.StatusItem.CONFIRMADO)

    return JsonResponse({"status": "confirmado"}, status=200)


@require_GET
def status_pagamento_pedido(request, codigo_unico):
    """
    Endpoint simples para o front-end fazer polling a cada 3-5 segundos
    na tela do QR Code e redirecionar assim que o Pix for pago.
    """
    pedido = Pedido.objects.filter(
        codigo_unico=codigo_unico, cliente=request.user
    ).first()
    if not pedido:
        return JsonResponse({"erro": "Pedido não encontrado"}, status=404)

    return JsonResponse(
        {
            "status": pedido.status,
            "expirado": pedido.esta_expirado,
            "expira_em": pedido.expira_em.isoformat() if pedido.expira_em else None,
        }
    )