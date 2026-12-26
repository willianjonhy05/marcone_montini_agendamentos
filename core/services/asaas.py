"""Integração com o Asaas (API v3) para a cobrança Pix do sinal.

Fluxo (documentação oficial, docs.asaas.com):
1. cliente (customer) criado uma vez e reaproveitado — o ID fica em
   ``Usuario.asaas_customer_id``; notificações do Asaas desligadas
   (``notificationDisabled``), quem comunica é o sistema/WhatsApp;
2. cobrança ``POST /payments`` com ``billingType=PIX``;
3. QR Code dinâmico em ``GET /payments/{id}/pixQrCode``
   (``encodedImage`` base64, ``payload`` copia-e-cola, ``expirationDate``).

Autenticação: header ``access_token`` com a chave de API (sandbox e
produção têm chaves e URLs próprias) + ``User-Agent`` do sistema.
Dados enviados ao Asaas: só os mínimos para emitir a cobrança (nome,
CPF, e-mail, celular) — nunca anamnese/dado de saúde.
"""

import re
from decimal import Decimal

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.models import Pagamento, Pedido, Usuario

from .pix import calcular_valores_pix, sanitizar_payload

# Status da cobrança Asaas que significam Pix pago. CONFIRMED = pago,
# saldo ainda não liberado (em conta PF pode ser bloqueio cautelar);
# RECEIVED = valor disponível. Os dois confirmam a reserva.
STATUS_PAGOS = {"RECEIVED", "CONFIRMED", "RECEIVED_IN_CASH"}


class AsaasError(Exception):
    """Erro de comunicação/configuração com o Asaas (sem dado pessoal)."""


def _apenas_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def _headers() -> dict:
    return {
        "access_token": settings.ASAAS_API_KEY,
        "Content-Type": "application/json",
        "accept": "application/json",
        "User-Agent": getattr(
            settings, "ASAAS_USER_AGENT", "marcone-montini-agendamentos"
        ),
    }


def _base_url() -> str:
    return settings.ASAAS_BASE_URL.rstrip("/")


def _requisitar(metodo: str, caminho: str, **kwargs) -> dict:
    if not settings.ASAAS_API_KEY:
        raise AsaasError(
            "ASAAS_API_KEY não configurada. Defina a chave (sandbox ou "
            "produção) no arquivo .env."
        )
    try:
        response = requests.request(
            metodo,
            f"{_base_url()}{caminho}",
            headers=_headers(),
            timeout=15,
            **kwargs,
        )
        dados = response.json() if response.content else {}
    except (requests.RequestException, ValueError) as exc:
        raise AsaasError(f"Falha ao conectar com o Asaas: {exc}") from exc
    if response.status_code not in (200, 201):
        # Mostra só code/description de errors[] (o detalhe que o Asaas
        # devolve para diagnosticar), com sequências longas de dígitos
        # mascaradas para não vazar CPF/telefone que venha na mensagem.
        detalhe = ""
        erros = dados.get("errors") if isinstance(dados, dict) else None
        if isinstance(erros, list):
            partes = []
            for erro in erros[:3]:
                if not isinstance(erro, dict):
                    continue
                codigo = str(erro.get("code") or "").strip()
                descricao = str(erro.get("description") or "").strip()
                descricao = re.sub(r"\d[\d.\-/ ]{5,}\d", "***", descricao)
                if codigo or descricao:
                    partes.append(f"{codigo}: {descricao}".strip(": "))
            if partes:
                detalhe = " Detalhe: " + "; ".join(partes)[:300]
        raise AsaasError(
            f"Erro Asaas ({response.status_code}) em {metodo} {caminho}."
            f"{detalhe}"
        )
    return dados


def consultar_cobranca_asaas(gateway_id: str) -> dict:
    """GET /payments/{id} — segunda trava além do token do webhook."""
    return _requisitar("GET", f"/payments/{gateway_id}")


def extrair_status_e_valor(payload: dict) -> tuple[bool, int | None]:
    """(pago, valor_pago_em_centavos) a partir da cobrança Asaas.

    Aceita o objeto ``payment`` do webhook ou a resposta da consulta.
    ``value`` é o valor da cobrança (o líquido é ``netValue``).
    """
    pagamento = payload.get("payment") or payload
    if pagamento.get("status") in STATUS_PAGOS:
        valor = pagamento.get("value")
        if valor is None:
            return True, None
        return True, int((Decimal(str(valor)) * 100).to_integral_value())
    return False, None


def _obter_ou_criar_cliente_asaas(cliente: Usuario) -> str:
    """Reaproveita o customer do cliente; cria (e guarda o ID) se preciso."""
    if cliente.asaas_customer_id:
        return cliente.asaas_customer_id

    cpf_limpo = _apenas_digitos(cliente.cpf)
    if len(cpf_limpo) != 11:
        raise AsaasError(
            "Cliente sem CPF válido cadastrado; o Asaas exige o CPF do "
            "pagador para emitir a cobrança Pix."
        )
    telefone_limpo = _apenas_digitos(cliente.telefone)
    if len(telefone_limpo) not in (10, 11):
        raise AsaasError(
            "Cliente sem telefone válido (DDD + número) cadastrado."
        )

    with transaction.atomic():
        # Trava a linha do usuário: duas requisições simultâneas não
        # criam dois customers para o mesmo cliente.
        usuario = Usuario.objects.select_for_update().get(pk=cliente.pk)
        if usuario.asaas_customer_id:
            return usuario.asaas_customer_id
        dados = _requisitar(
            "POST",
            "/customers",
            json={
                "name": usuario.nome_completo,
                "cpfCnpj": cpf_limpo,
                "email": usuario.email,
                "mobilePhone": telefone_limpo,
                "externalReference": f"usuario-{usuario.pk}",
                "notificationDisabled": True,
            },
        )
        customer_id = dados.get("id", "")
        if not customer_id:
            raise AsaasError("Asaas não retornou o ID do cliente.")
        usuario.asaas_customer_id = customer_id
        usuario.save(update_fields=["asaas_customer_id"])
        cliente.asaas_customer_id = customer_id
        return customer_id


def _buscar_cobranca_existente(
    external_reference: str, valor: Decimal
) -> dict | None:
    """Idempotência de criação: retry após timeout reaproveita a cobrança.

    O Asaas não tem chave de idempotência na criação; a referência
    externa determinística permite achar a cobrança já criada para este
    pedido em vez de gerar uma segunda.
    """
    dados = _requisitar(
        "GET", "/payments", params={"externalReference": external_reference}
    )
    for cobranca in dados.get("data") or []:
        if cobranca.get("externalReference") != external_reference:
            continue
        if cobranca.get("status") not in ("PENDING", "OVERDUE"):
            continue
        if Decimal(str(cobranca.get("value"))) == valor:
            return cobranca
    return None


def criar_cobranca_pix_asaas(pedido: Pedido) -> Pagamento:
    """Cria a cobrança Pix do sinal (50% + taxa fixa) no Asaas.

    O QR Code dinâmico do Asaas vence 12 meses após o vencimento da
    cobrança; quem manda no prazo é a expiração da reserva no sistema —
    Pix pago depois dela cai em tratamento manual, nunca confirma por
    cima de horário revendido.
    """
    valores = calcular_valores_pix(pedido.valor_total, pedido.valor_sinal)
    customer_id = _obter_ou_criar_cliente_asaas(pedido.cliente)
    external_reference = f"pedido-{pedido.codigo_unico}"

    cobranca = _buscar_cobranca_existente(
        external_reference, valores.valor_cobranca
    )
    if cobranca is None:
        cobranca = _requisitar(
            "POST",
            "/payments",
            json={
                "customer": customer_id,
                "billingType": "PIX",
                "value": float(valores.valor_cobranca),
                "dueDate": timezone.localdate().isoformat(),
                "description": "Sinal (50%) + taxa Pix - Agendamento Massoterapia",
                "externalReference": external_reference,
            },
        )
    gateway_id = cobranca.get("id", "")
    if not gateway_id:
        raise AsaasError("Asaas não retornou o ID da cobrança.")

    try:
        qr = _requisitar("GET", f"/payments/{gateway_id}/pixQrCode")
    except AsaasError:
        # Sem QR Code a cobrança não é pagável pelo cliente e nenhum
        # Pagamento local foi criado. Apaga a cobrança no Asaas para a
        # próxima tentativa gerar uma nova (ex.: depois de cadastrar a
        # chave Pix na conta, cobranças antigas não se corrigem) em vez
        # de reaproveitar esta pelo externalReference e repetir o erro.
        try:
            _requisitar("DELETE", f"/payments/{gateway_id}")
        except AsaasError:
            pass
        raise
    encoded_image = qr.get("encodedImage") or ""
    qr_code_data_uri = (
        f"data:image/png;base64,{encoded_image}" if encoded_image else ""
    )

    return Pagamento.objects.create(
        pedido=pedido,
        tipo=Pagamento.TipoPagamento.SINAL_PIX,
        metodo=Pagamento.MetodoPresencial.PIX,
        gateway_id=gateway_id,
        valor=valores.valor_cobranca,
        valor_sinal_liquido=valores.valor_sinal,
        valor_taxa=valores.valor_taxa,
        taxa_percentual_aplicada=valores.taxa_percentual,
        taxa_fixa_aplicada=valores.taxa_fixa,
        status=Pagamento.StatusPagamento.PENDENTE,
        pix_copia_e_cola=qr.get("payload", ""),
        pix_qr_code_url=qr_code_data_uri,
        payload_webhook=sanitizar_payload(cobranca),
    )
