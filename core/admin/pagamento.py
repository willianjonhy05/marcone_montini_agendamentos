from django.contrib import admin

from ..models import EventoWebhook, Pagamento


@admin.register(Pagamento)
class PagamentoAdmin(admin.ModelAdmin):
    list_display = (
        "pedido",
        "tipo",
        "metodo",
        "valor",
        "valor_sinal_liquido",
        "valor_taxa",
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
        "valor_sinal_liquido",
        "valor_taxa",
        "taxa_percentual_aplicada",
        "taxa_fixa_aplicada",
        "gateway_id",
        "pix_copia_e_cola",
        "pix_qr_code_url",
        "payload_webhook",
        "pago_em",
        "criado_em",
    )

@admin.register(EventoWebhook)
class EventoWebhookAdmin(admin.ModelAdmin):
    list_display = ("recebido_em", "gateway_id", "autenticado", "resultado")
    list_filter = ("autenticado", "resultado")
    search_fields = ("gateway_id",)
    readonly_fields = (
        "gateway_id",
        "autenticado",
        "resultado",
        "payload",
        "recebido_em",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
