"""Conta do sinal Pix com taxa repassada e utilidades do webhook Asaas.

Regra decidida pelo Willian/Marcone (26/12/2026): sinal de 50% via Pix no
ato do agendamento, restante presencial, e **custos/taxas acrescidos ao
valor** — o profissional recebe os 50% líquidos e o cliente paga
sinal + taxa.

No Asaas a taxa do Pix recebido é **fixa por transação** (página oficial
de preços: R$ 0,99 nos 3 primeiros meses da conta e R$ 1,99 depois, com
aviso de que vale a condição do contrato — confira em Menu do usuário >
Taxas na conta do Marcone). Por isso não há gross-up percentual:

    cobrança = sinal + taxa fixa

Exemplo com o padrão: serviço R$ 120,00 -> sinal R$ 60,00 -> cobrança
R$ 61,99 (taxa de R$ 1,99) -> líquido R$ 60,00 após o desconto.
Configurável por ambiente (ajuste para 0.99 no período promocional, se
for o caso da conta):

    ASAAS_PIX_TAXA_FIXA=1.99
"""

import hmac
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

CENTAVO = Decimal("0.01")


@dataclass(frozen=True)
class ValoresPix:
    valor_total: Decimal
    valor_sinal: Decimal  # 50% líquidos do profissional
    valor_taxa: Decimal  # repassada ao cliente
    valor_cobranca: Decimal  # total do Pix (sinal + taxa)
    valor_restante: Decimal  # presencial (total - sinal)
    taxa_percentual: Decimal  # sempre 0 no Asaas (retrato histórico)
    taxa_fixa: Decimal

    def como_dict(self) -> dict:
        return {
            "valor_total": self.valor_total,
            "valor_sinal": self.valor_sinal,
            "valor_taxa": self.valor_taxa,
            "valor_cobranca": self.valor_cobranca,
            "valor_restante": self.valor_restante,
            "taxa_percentual": self.taxa_percentual,
            "taxa_fixa": self.taxa_fixa,
        }


def _decimal_config(nome: str, padrao: str) -> Decimal:
    valor = getattr(settings, nome, padrao)
    return Decimal(str(valor))


def calcular_valores_pix(
    valor_total: Decimal,
    valor_sinal: Decimal,
    taxa_fixa: Decimal | None = None,
) -> ValoresPix:
    """Calcula a cobrança Pix para o profissional receber o sinal líquido."""
    if taxa_fixa is None:
        taxa_fixa = _decimal_config("ASAAS_PIX_TAXA_FIXA", "1.99")
    if taxa_fixa < 0:
        raise ValueError("Taxa fixa do Pix não pode ser negativa.")

    valor_total = Decimal(valor_total).quantize(CENTAVO)
    valor_sinal = Decimal(valor_sinal).quantize(CENTAVO)
    taxa_fixa = Decimal(taxa_fixa).quantize(CENTAVO)
    cobranca = (valor_sinal + taxa_fixa).quantize(CENTAVO)

    return ValoresPix(
        valor_total=valor_total,
        valor_sinal=valor_sinal,
        valor_taxa=(cobranca - valor_sinal).quantize(CENTAVO),
        valor_cobranca=cobranca,
        valor_restante=(valor_total - valor_sinal).quantize(CENTAVO),
        taxa_percentual=Decimal("0"),
        taxa_fixa=taxa_fixa,
    )


def validar_token_webhook(token_recebido: str) -> bool:
    """Valida o header ``asaas-access-token`` do webhook Asaas.

    O Asaas envia, em cada notificação, o ``authToken`` definido na
    configuração do webhook (painel/API), no header
    ``asaas-access-token`` (documentação oficial de webhooks).
    Comparação em tempo constante. Sem token configurado ou sem header,
    recusa — webhook nunca confirma sem autenticidade.
    """
    esperado = getattr(settings, "ASAAS_WEBHOOK_TOKEN", "") or ""
    if not esperado or not token_recebido:
        return False
    return hmac.compare_digest(esperado, token_recebido.strip())


_CAMPOS_SENSIVEIS = {
    "tax_id",
    "cpf",
    "cpfCnpj",
    "email",
    "phones",
    "phone",
    "mobilePhone",
    "name",
}


def sanitizar_payload(dados):
    """Remove dados pessoais do payload antes de guardar no banco/log."""
    if isinstance(dados, dict):
        return {
            chave: sanitizar_payload(valor)
            for chave, valor in dados.items()
            if chave not in _CAMPOS_SENSIVEIS
        }
    if isinstance(dados, list):
        return [sanitizar_payload(item) for item in dados]
    return dados
