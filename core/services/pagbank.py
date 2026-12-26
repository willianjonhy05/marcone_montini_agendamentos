import re
from decimal import Decimal

import requests
from django.conf import settings
from django.utils import timezone

from core.models import Pagamento, Pedido


class PagBankError(Exception):
    """Exceção personalizada para erros de comunicação com o PagBank."""


def _apenas_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def _valor_para_centavos(valor: Decimal) -> int:
    """Converte Decimal('120.50') para 12050."""
    return int((valor * Decimal("100")).to_integral_value())


def criar_cobranca_pix_pagbank(pedido: Pedido) -> Pagamento:
    """
    Cria um pedido com QR Code Pix na API do PagBank para o sinal de 50%.
    Retorna a instância do model Pagamento criada.
    """
    cliente = pedido.cliente
    cpf_limpo = _apenas_digitos(cliente.cpf)
    telefone_limpo = _apenas_digitos(cliente.telefone)

    # O PagBank exige DDD (2 dígitos) + número (8 ou 9 dígitos)
    ddd = telefone_limpo[:2] if len(telefone_limpo) >= 10 else "86"
    numero = telefone_limpo[2:] if len(telefone_limpo) >= 10 else "999999999"

    valor_centavos = _valor_para_centavos(pedido.valor_sinal)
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
                "name": "Sinal (50%) - Agendamento Massoterapia",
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

    headers = {
        "Authorization": f"Bearer {settings.PAGBANK_TOKEN}",
        "Content-Type": "application/json",
        "accept": "*/*",
    }

    url = f"{settings.PAGBANK_BASE_URL.rstrip('/')}/orders"

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=15)
        dados = response.json()
    except requests.RequestException as exc:
        raise PagBankError(f"Falha ao conectar com o PagBank: {exc}") from exc

    if response.status_code not in (200, 201):
        raise PagBankError(
            f"Erro PagBank ({response.status_code}): {dados}"
        )

    qr_code = (dados.get("qr_codes") or [{}])[0]
    links = qr_code.get("links") or []
    qr_code_png_url = next(
        (link["href"] for link in links if link.get("media") == "image/png"),
        "",
    )

    pagamento = Pagamento.objects.create(
        pedido=pedido,
        tipo=Pagamento.TipoPagamento.SINAL_PIX,
        metodo=Pagamento.MetodoPresencial.PIX,
        gateway_id=dados.get("id", ""),
        valor=pedido.valor_sinal,
        status=Pagamento.StatusPagamento.PENDENTE,
        pix_copia_e_cola=qr_code.get("text", ""),
        pix_qr_code_url=qr_code_png_url,
        payload_webhook=dados,
    )
    return pagamento