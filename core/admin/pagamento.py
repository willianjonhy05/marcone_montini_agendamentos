from django.contrib import admin

from ..models import Pagamento


@admin.register(Pagamento)
class PagamentoAdmin(admin.ModelAdmin):
    list_display = (
        "pedido",
        "tipo",
        "metodo",
        "valor",
        "status",
        "gateway_id",
        "pago_em",
    )
    list_filter = ("status", "tipo", "metodo", "criado_em")
    search_fields = (
        "gateway_id",
        "pedido__codigo_unico",
        "pedido__cliente__nome_completo",
        "pedido__cliente__cpf",
    )
    readonly_fields = (
        "gateway_id",
        "pix_copia_e_cola",
        "pix_qr_code_url",
        "payload_webhook",
        "pago_em",
        "criado_em",
    )