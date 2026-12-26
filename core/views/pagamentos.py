import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from core.models import EventoWebhook, Pagamento, Pedido
from core.services.pagamentos import processar_pagamento_confirmado
from core.services.pagbank import (
    PagBankError,
    consultar_pedido_pagbank,
    extrair_status_e_valor,
)
from core.services.pix import sanitizar_payload, validar_assinatura_webhook


def _registrar_evento(gateway_id, autenticado, resultado, payload):
    EventoWebhook.objects.create(
        gateway_id=gateway_id or "",
        autenticado=autenticado,
        resultado=resultado,
        payload=sanitizar_payload(payload) if payload else None,
    )


@csrf_exempt
@require_POST
def webhook_pagbank(request):
    """Recebe notificações do PagBank, validando a autenticidade.

    O header x-authenticity-token é o SHA-256 de "{token}-{corpo bruto}"
    (documentação oficial do PagBank). Sem assinatura válida, a
    notificação é recusada e NADA é confirmado. Como segunda trava, o
    pedido é reconsultado na API do PagBank antes de confirmar
    (PAGBANK_WEBHOOK_RECONSULTAR, padrão ligado).
    """
    corpo_bruto = request.body
    assinatura = request.headers.get("x-authenticity-token", "")

    try:
        payload = json.loads(corpo_bruto.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"erro": "JSON inválido"}, status=400)

    order_id = payload.get("id")

    if not validar_assinatura_webhook(corpo_bruto, assinatura):
        _registrar_evento(order_id, False, "assinatura_invalida", payload)
        return JsonResponse({"erro": "Assinatura inválida"}, status=401)

    if not order_id:
        _registrar_evento(order_id, True, "sem_id", payload)
        return JsonResponse({"erro": "ID do pedido ausente"}, status=400)

    pagamento = Pagamento.objects.filter(gateway_id=order_id).first()
    if not pagamento:
        _registrar_evento(order_id, True, "pagamento_nao_encontrado", payload)
        return JsonResponse({"erro": "Pagamento não encontrado"}, status=404)

    # Segunda trava: a API do PagBank é a verdade, o webhook é o aviso.
    if getattr(settings, "PAGBANK_WEBHOOK_RECONSULTAR", True):
        try:
            payload = consultar_pedido_pagbank(order_id)
        except PagBankError:
            _registrar_evento(order_id, True, "reconsulta_falhou", payload)
            # 503 faz o PagBank reenviar a notificação depois.
            return JsonResponse(
                {"erro": "Falha ao reconsultar o PagBank"}, status=503
            )

    pago, valor_pago_centavos = extrair_status_e_valor(payload)
    if not pago:
        _registrar_evento(order_id, True, "ignorado_nao_pago", payload)
        return JsonResponse({"status": "ignorado"}, status=200)

    resultado = processar_pagamento_confirmado(
        pagamento.pk,
        payload,
        valor_pago_centavos=valor_pago_centavos,
    )
    _registrar_evento(order_id, True, resultado, payload)
    return JsonResponse({"status": resultado}, status=200)


@require_GET
def status_pagamento_pedido(request, codigo_unico):
    """Polling da tela do QR Code (só o dono do pedido)."""
    if not request.user.is_authenticated:
        return JsonResponse({"erro": "Não autenticado"}, status=401)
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
