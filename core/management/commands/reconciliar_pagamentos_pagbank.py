from django.core.management.base import BaseCommand

from core.models import Pagamento
from core.services.pagamentos import processar_pagamento_confirmado
from core.services.pagbank import (
    PagBankError,
    consultar_pedido_pagbank,
    extrair_status_e_valor,
)


class Command(BaseCommand):
    help = (
        "Reconcilia pagamentos pendentes consultando a API do PagBank "
        "(webhook perdido não deixa cliente pago sem confirmação). "
        "Agende no cron em produção."
    )

    def handle(self, *args, **options):
        pendentes = Pagamento.objects.filter(
            tipo=Pagamento.TipoPagamento.SINAL_PIX,
            status=Pagamento.StatusPagamento.PENDENTE,
        ).exclude(gateway_id="")
        confirmados = 0
        for pagamento in pendentes:
            try:
                dados = consultar_pedido_pagbank(pagamento.gateway_id)
            except PagBankError as exc:
                self.stderr.write(f"{pagamento.gateway_id}: {exc}")
                continue
            pago, valor_centavos = extrair_status_e_valor(dados)
            if pago:
                resultado = processar_pagamento_confirmado(
                    pagamento.pk, dados, valor_pago_centavos=valor_centavos
                )
                confirmados += int(resultado == "confirmado")
                self.stdout.write(f"{pagamento.gateway_id}: {resultado}")
        self.stdout.write(
            self.style.SUCCESS(
                f"Reconciliação concluída: {confirmados} confirmado(s)."
            )
        )
