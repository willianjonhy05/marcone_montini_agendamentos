import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from core.models import EventoWebhook, Pagamento, Pedido
from core.services.asaas import (
    AsaasError,
    consultar_cobranca_asaas,
    extrair_status_e_valor,
)
from core.services.pagamentos import processar_pagamento_confirmado
from core.services.pix import sanitizar_payload, validar_token_webhook

# Eventos que confirmam o Pix. Os demais (criada, vencida, estornada…)
# são registrados e respondidos com 200, sem tocar no agendamento.
EVENTOS_CONFIRMACAO = {"PAYMENT_RECEIVED", "PAYMENT_CONFIRMED"}


def _registrar_evento(evento_id, gateway_id, autenticado, resultado, payload):
    EventoWebhook.objects.create(
        evento_id=evento_id or "",
        gateway_id=gateway_id or "",
        autenticado=autenticado,
        resultado=resultado,
        payload=sanitizar_payload(payload) if payload else None,
    )


@csrf_exempt
@require_POST
def webhook_asaas(request):
    """Recebe notificações do Asaas, validando a autenticidade.

    O header ``asaas-access-token`` traz o authToken configurado no
    webhook (painel do Asaas); sem ele válido, a notificação é recusada
    e NADA é confirmado. Como segunda trava, a cobrança é reconsultada
    na API do Asaas antes de confirmar (ASAAS_WEBHOOK_RECONSULTAR,
    padrão ligado). Entrega é "at least once": evento repetido responde
    ``ja_processado`` sem duplicar efeito.
    """
    token = request.headers.get("asaas-access-token", "")

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"erro": "JSON inválido"}, status=400)

    evento_id = payload.get("id")
    evento = payload.get("event")
    cobranca = payload.get("payment") or {}
    gateway_id = cobranca.get("id")

    if not validar_token_webhook(token):
        _registrar_evento(evento_id, gateway_id, False, "token_invalido", payload)
        return JsonResponse({"erro": "Token inválido"}, status=401)

    if evento not in EVENTOS_CONFIRMACAO:
        _registrar_evento(evento_id, gateway_id, True, "ignorado_evento", payload)
        return JsonResponse({"status": "ignorado"}, status=200)

    if not gateway_id:
        _registrar_evento(evento_id, gateway_id, True, "sem_id", payload)
        return JsonResponse({"erro": "ID da cobrança ausente"}, status=400)

    # Idempotência por evento: reentrega do mesmo evento já concluído
    # não reprocessa (a fila do Asaas reenvia em caso de falha).
    if evento_id and EventoWebhook.objects.filter(
        evento_id=evento_id,
        resultado__in=("confirmado", "tratamento_manual", "ja_processado"),
    ).exists():
        return JsonResponse({"status": "ja_processado"}, status=200)

    pagamento = Pagamento.objects.filter(gateway_id=gateway_id).first()
    if not pagamento:
        _registrar_evento(
            evento_id, gateway_id, True, "pagamento_nao_encontrado", payload
        )
        return JsonResponse({"erro": "Pagamento não encontrado"}, status=404)

    # Segunda trava: a API do Asaas é a verdade, o webhook é o aviso.
    dados_cobranca = cobranca
    if getattr(settings, "ASAAS_WEBHOOK_RECONSULTAR", True):
        try:
            dados_cobranca = consultar_cobranca_asaas(gateway_id)
        except AsaasError:
            _registrar_evento(
                evento_id, gateway_id, True, "reconsulta_falhou", payload
            )
            # 503 faz o Asaas reenviar a notificação depois.
            return JsonResponse(
                {"erro": "Falha ao reconsultar o Asaas"}, status=503
            )

    pago, valor_pago_centavos = extrair_status_e_valor(dados_cobranca)
    if not pago:
        _registrar_evento(evento_id, gateway_id, True, "ignorado_nao_pago", payload)
        return JsonResponse({"status": "ignorado"}, status=200)

    resultado = processar_pagamento_confirmado(
        pagamento.pk,
        dados_cobranca,
        valor_pago_centavos=valor_pago_centavos,
    )
    _registrar_evento(evento_id, gateway_id, True, resultado, payload)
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
