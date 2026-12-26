import re
from decimal import Decimal

import requests
from django.conf import settings
from django.utils import timezone

from core.models import Pagamento, Pedido

from .pix import calcular_valores_pix, sanitizar_payload


class PagBankError(Exception):
    """Exceção personalizada para erros de comunicação com o PagBank."""


def _apenas_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def _valor_para_centavos(valor: Decimal) -> int:
    """Converte Decimal('120.50') para 12050."""
    return int((valor * Decimal("100")).to_integral_value())


def _headers(idempotency_key: str | None = None) -> dict:
    headers = {
        "Authorization": f"Bearer {settings.PAGBANK_TOKEN}",
        "Content-Type": "application/json",
        "accept": "*/*",
    }
    if idempotency_key:
        headers["x-idempotency-key"] = idempotency_key
    return headers


def consultar_pedido_pagbank(gateway_id: str) -> dict:
    """GET /orders/{id} — segunda trava além da assinatura do webhook."""
    url = f"{settings.PAGBANK_BASE_URL.rstrip('/')}/orders/{gateway_id}"
    try:
        response = requests.get(url, headers=_headers(), timeout=15)
        dados = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise PagBankError(f"Falha ao consultar o PagBank: {exc}") from exc
    if response.status_code != 200:
        raise PagBankError(
            f"Erro PagBank ao consultar pedido ({response.status_code})."
        )
    return dados


def extrair_status_e_valor(payload: dict) -> tuple[bool, int | None]:
    """(pago, valor_pago_em_centavos) a partir do payload de um pedido."""
    charges = payload.get("charges") or []
    for charge in charges:
        if charge.get("status") == "PAID":
            valor = (charge.get("amount") or {}).get("value")
            return True, int(valor) if valor is not None else None
    return False, None


def criar_cobranca_pix_pagbank(pedido: Pedido) -> Pagamento:
    """Cria um pedido com QR Code Pix na API do PagBank.

    O valor cobrado é sinal (50%) + taxa do Pix repassada ao cliente, para
    o profissional receber os 50% líquidos (ver core/services/pix.py).
    Retorna a instância do model Pagamento criada, com o retrato da conta.
    """
    if not settings.PAGBANK_TOKEN:
        raise PagBankError(
            "PAGBANK_TOKEN não configurado. Defina o token (sandbox ou "
            "produção) no arquivo .env."
        )

    cliente = pedido.cliente
    cpf_limpo = _apenas_digitos(cliente.cpf)
    if len(cpf_limpo) != 11:
        raise PagBankError(
            "Cliente sem CPF válido cadastrado; o PagBank exige o CPF do "
            "pagador para emitir a cobrança Pix."
        )
    telefone_limpo = _apenas_digitos(cliente.telefone)
    if len(telefone_limpo) not in (10, 11):
        raise PagBankError(
            "Cliente sem telefone válido (DDD + número) cadastrado."
        )
    ddd, numero = telefone_limpo[:2], telefone_limpo[2:]

    valores = calcular_valores_pix(pedido.valor_total, pedido.valor_sinal)
    valor_centavos = _valor_para_centavos(valores.valor_cobranca)
    expiracao_iso = timezone.localtime(pedido.expira_em).isoformat(
        timespec="seconds"
    )

    payload = {
        "reference_id": str(pedido.codigo_unico),
        "customer": {
            "name": cliente.nome_completo,
            "email": cliente.email,
            "tax_id": cpf_limpo,
            "phones": [
                {
                    "country": "55",
                    "area": ddd,
                    "number": numero,
                    "type": "MOBILE",
                }
            ],
        },
        "items": [
            {
                "reference_id": str(pedido.codigo_unico),
                "name": "Sinal (50%) + taxa Pix - Agendamento Massoterapia",
                "quantity": 1,
                "unit_amount": valor_centavos,
            }
        ],
        "qr_codes": [
            {
                "amount": {"value": valor_centavos},
                "expiration_date": expiracao_iso,
            }
        ],
    }
    if settings.PAGBANK_WEBHOOK_URL:
        payload["notification_urls"] = [settings.PAGBANK_WEBHOOK_URL]

    # Chave de idempotência estável por tentativa: um retry por timeout
    # devolve o mesmo pedido em vez de gerar uma segunda cobrança.
    tentativa = pedido.pagamentos.count() + 1
    idempotency_key = f"{pedido.codigo_unico}-sinal-{tentativa}"

    url = f"{settings.PAGBANK_BASE_URL.rstrip('/')}/orders"
    try:
        response = requests.post(
            url,
            json=payload,
            headers=_headers(idempotency_key),
            timeout=15,
        )
        dados = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise PagBankError(f"Falha ao conectar com o PagBank: {exc}") from exc

    if response.status_code not in (200, 201):
        raise PagBankError(f"Erro PagBank ({response.status_code}): {dados}")

    # Aceita os dois formatos de resposta já vistos na API de Pedidos:
    # qr_codes[] no topo ou charges[].qr_code.
    qr_code = (dados.get("qr_codes") or [{}])[0]
    if not qr_code.get("text"):
        charges = dados.get("charges") or [{}]
        qr_code = charges[0].get("qr_code") or {}
    links = qr_code.get("links") or []
    qr_code_png_url = next(
        (
            link["href"]
            for link in links
            if link.get("media") == "image/png"
            or link.get("rel") == "QRCODE.PNG"
        ),
        "",
    )

    return Pagamento.objects.create(
        pedido=pedido,
        tipo=Pagamento.TipoPagamento.SINAL_PIX,
        metodo=Pagamento.MetodoPresencial.PIX,
        gateway_id=dados.get("id", ""),
        valor=valores.valor_cobranca,
        valor_sinal_liquido=valores.valor_sinal,
        valor_taxa=valores.valor_taxa,
        taxa_percentual_aplicada=valores.taxa_percentual,
        taxa_fixa_aplicada=valores.taxa_fixa,
        status=Pagamento.StatusPagamento.PENDENTE,
        pix_copia_e_cola=qr_code.get("text", ""),
        pix_qr_code_url=qr_code_png_url,
        payload_webhook=sanitizar_payload(dados),
    )
