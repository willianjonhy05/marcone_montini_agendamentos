"""Conta do sinal Pix com taxa repassada e utilidades do webhook PagBank.

Regra decidida pelo Willian/Marcone (26/12/2026): sinal de 50% via Pix no
ato do agendamento, restante presencial, e **custos/taxas acrescidos ao
valor** — ou seja, o profissional recebe os 50% líquidos e o cliente paga
sinal + taxa.

A taxa do Pix no PagBank varia por plano/conta (a página oficial do
Checkout divulga 1,89% para Pix, com aviso de variação por negociação
comercial; o valor que vale é o do painel da conta, em Vendas > Taxas e
Tarifas). Por isso percentual e fixa são configuráveis por ambiente:

    PAGBANK_PIX_TAXA_PERCENTUAL=1.89   # padrão sugerido, confira na conta
    PAGBANK_PIX_TAXA_FIXA=0.00

Conta (gross-up): a taxa incide sobre o total cobrado, então

    cobrança = teto_em_centavos((sinal + taxa_fixa) / (1 - taxa_percentual))

O teto (ROUND_CEILING) garante que, depois de o PagBank descontar a taxa
sobre a cobrança, o líquido nunca fica abaixo do sinal de 50%.
Exemplo: serviço R$ 120,00 -> sinal R$ 60,00 -> com 1,89% a cobrança é
R$ 61,16 (taxa de R$ 1,16); o desconto de 1,89% sobre R$ 61,16 é
R$ 1,1559..., líquido R$ 60,004... >= R$ 60,00.
"""

import hashlib
import hmac
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING

from django.conf import settings

CENTAVO = Decimal("0.01")


@dataclass(frozen=True)
class ValoresPix:
    valor_total: Decimal
    valor_sinal: Decimal  # 50% líquidos do profissional
    valor_taxa: Decimal  # repassada ao cliente
    valor_cobranca: Decimal  # total do Pix (sinal + taxa)
    valor_restante: Decimal  # presencial (total - sinal)
    taxa_percentual: Decimal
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
    taxa_percentual: Decimal | None = None,
    taxa_fixa: Decimal | None = None,
) -> ValoresPix:
    """Calcula a cobrança Pix para o profissional receber o sinal líquido."""
    if taxa_percentual is None:
        taxa_percentual = _decimal_config("PAGBANK_PIX_TAXA_PERCENTUAL", "1.89")
    if taxa_fixa is None:
        taxa_fixa = _decimal_config("PAGBANK_PIX_TAXA_FIXA", "0.00")

    valor_total = Decimal(valor_total).quantize(CENTAVO)
    valor_sinal = Decimal(valor_sinal).quantize(CENTAVO)
    fracao = taxa_percentual / Decimal("100")

    if fracao >= 1:
        raise ValueError("Taxa percentual do Pix deve ser menor que 100%.")
    if fracao == 0 and taxa_fixa == 0:
        cobranca = valor_sinal
    else:
        cobranca = ((valor_sinal + taxa_fixa) / (Decimal("1") - fracao)).quantize(
            CENTAVO, rounding=ROUND_CEILING
        )

    return ValoresPix(
        valor_total=valor_total,
        valor_sinal=valor_sinal,
        valor_taxa=(cobranca - valor_sinal).quantize(CENTAVO),
        valor_cobranca=cobranca,
        valor_restante=(valor_total - valor_sinal).quantize(CENTAVO),
        taxa_percentual=taxa_percentual,
        taxa_fixa=taxa_fixa,
    )


def validar_assinatura_webhook(corpo_bruto: bytes, assinatura_recebida: str) -> bool:
    """Valida o header ``x-authenticity-token`` do PagBank.

    Conforme a documentação oficial ("Confirmar autenticidade da
    notificação", developer.pagbank.com.br): o header é o SHA-256 hex de
    ``"{token_da_conta}-{corpo_bruto}"``, calculado sobre o corpo
    exatamente como chegou (sem reformatar o JSON). Comparação em tempo
    constante. Sem token configurado ou sem header, recusa.
    """
    token = getattr(settings, "PAGBANK_TOKEN", "") or ""
    if not token or not assinatura_recebida:
        return False
    esperado = hashlib.sha256(
        token.encode("utf-8") + b"-" + corpo_bruto
    ).hexdigest()
    return hmac.compare_digest(esperado, assinatura_recebida.strip().lower())


_CAMPOS_SENSIVEIS = {"tax_id", "email", "phones", "phone", "cpf"}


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
