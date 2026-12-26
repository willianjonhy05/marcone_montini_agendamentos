from django.contrib import admin, messages
from django.db import transaction
from django.utils import timezone

from ..models import (
    ItemAgendamento,
    Pagamento,
    Pedido,
    SolicitacaoReagendamento,
)
from ..services.agenda import (
    expirar_pedidos_vencidos,
    trava_agenda,
    verificar_horario_disponivel,
)


class ItemAgendamentoInline(admin.TabularInline):
    model = ItemAgendamento
    extra = 0
    readonly_fields = ("data_hora_fim", "criado_em")
    fields = (
        "servico",
        "data_hora_inicio",
        "data_hora_fim",
        "preco_no_momento",
        "status",
        "observacao_cliente",
    )


class PagamentoInline(admin.TabularInline):
    model = Pagamento
    extra = 0
    readonly_fields = ("gateway_id", "pago_em", "criado_em")
    fields = ("tipo", "metodo", "valor", "status", "gateway_id", "pago_em")


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = (
        "codigo_curto",
        "cliente",
        "valor_total",
        "valor_sinal",
        "status",
        "criado_em",
        "expira_em",
    )
    list_filter = ("status", "criado_em")
    search_fields = (
        "codigo_unico",
        "cliente__nome_completo",
        "cliente__email",
        "cliente__cpf",
    )
    readonly_fields = ("codigo_unico", "criado_em", "expira_em")
    inlines = (ItemAgendamentoInline, PagamentoInline)
    actions = ("registrar_restante_recebido",)

    @admin.action(description="Registrar restante presencial recebido")
    def registrar_restante_recebido(self, request, queryset):
        registrados = 0
        for pedido in queryset.filter(
            status=Pedido.StatusPedido.PAGO_PARCIAL
        ):
            Pagamento.objects.create(
                pedido=pedido,
                tipo=Pagamento.TipoPagamento.RESTANTE_PRESENCIAL,
                metodo=Pagamento.MetodoPresencial.PIX,
                valor=pedido.valor_restante,
                status=Pagamento.StatusPagamento.PAGO,
                pago_em=timezone.now(),
            )
            pedido.status = Pedido.StatusPedido.CONCLUIDO
            pedido.save(update_fields=["status"])
            pedido.itens.filter(
                status=ItemAgendamento.StatusItem.CONFIRMADO
            ).update(status=ItemAgendamento.StatusItem.CONCLUIDO)
            registrados += 1
        self.message_user(
            request,
            f"{registrados} pedido(s) concluído(s) com restante registrado.",
            messages.SUCCESS,
        )

    @admin.display(description="Código")
    def codigo_curto(self, obj):
        return str(obj.codigo_unico)[:8]


@admin.register(ItemAgendamento)
class ItemAgendamentoAdmin(admin.ModelAdmin):
    list_display = (
        "servico",
        "cliente",
        "data_hora_inicio",
        "data_hora_fim",
        "preco_no_momento",
        "status",
    )
    list_filter = ("status", "servico", "data_hora_inicio")
    search_fields = (
        "pedido__cliente__nome_completo",
        "pedido__codigo_unico",
        "servico__nome",
    )
    readonly_fields = ("data_hora_fim", "criado_em", "atualizado_em")
    actions = ("marcar_como_concluido", "marcar_como_no_show")

    @admin.display(description="Cliente", ordering="pedido__cliente__nome_completo")
    def cliente(self, obj):
        return obj.pedido.cliente.nome_completo

    @admin.action(description="Marcar selecionados como Concluído")
    def marcar_como_concluido(self, request, queryset):
        queryset.update(status=ItemAgendamento.StatusItem.CONCLUIDO)

    @admin.action(description="Marcar selecionados como Falta (No-Show)")
    def marcar_como_no_show(self, request, queryset):
        queryset.update(status=ItemAgendamento.StatusItem.NO_SHOW)


@admin.register(SolicitacaoReagendamento)
class SolicitacaoReagendamentoAdmin(admin.ModelAdmin):
    list_display = (
        "item_agendamento",
        "solicitado_por",
        "nova_data_hora_inicio",
        "status",
        "criado_em",
    )
    list_filter = ("status", "solicitado_por", "criado_em")
    search_fields = (
        "item_agendamento__pedido__cliente__nome_completo",
        "item_agendamento__servico__nome",
        "motivo",
    )
    readonly_fields = ("nova_data_hora_fim", "criado_em", "resolvido_em")
    actions = ("aprovar_solicitacoes", "recusar_solicitacoes")

    @admin.action(description="Aprovar solicitações de reagendamento")
    def aprovar_solicitacoes(self, request, queryset):
        pendentes = queryset.filter(
            status=SolicitacaoReagendamento.StatusSolicitacao.PENDENTE
        ).select_related("item_agendamento", "item_agendamento__servico")

        aprovadas = 0
        recusadas_conflito = 0
        with trava_agenda():
            expirar_pedidos_vencidos()
            for solicitacao in pendentes:
                item = solicitacao.item_agendamento
                disponivel, _ = verificar_horario_disponivel(
                    data_hora_inicio=solicitacao.nova_data_hora_inicio,
                    duracao_minutos=item.servico.duracao_minutos,
                    ignorar_item_id=item.pk,
                )
                if not disponivel:
                    recusadas_conflito += 1
                    continue
                item.data_hora_inicio = solicitacao.nova_data_hora_inicio
                item.status = ItemAgendamento.StatusItem.CONFIRMADO
                item.save()
                solicitacao.status = (
                    SolicitacaoReagendamento.StatusSolicitacao.APROVADO
                )
                solicitacao.resolvido_em = timezone.now()
                solicitacao.save(update_fields=["status", "resolvido_em"])
                aprovadas += 1
        self.message_user(
            request,
            f"{aprovadas} reagendamento(s) aprovado(s); "
            f"{recusadas_conflito} mantido(s) pendente(s) por conflito "
            "de horário.",
            messages.SUCCESS if aprovadas else messages.WARNING,
        )

    @admin.action(description="Recusar solicitações de reagendamento")
    def recusar_solicitacoes(self, request, queryset):
        pendentes = queryset.filter(
            status=SolicitacaoReagendamento.StatusSolicitacao.PENDENTE
        ).select_related("item_agendamento")

        with transaction.atomic():
            for solicitacao in pendentes:
                item = solicitacao.item_agendamento
                if item.status == ItemAgendamento.StatusItem.EM_REAGENDAMENTO:
                    item.status = ItemAgendamento.StatusItem.CONFIRMADO
                    item.save(update_fields=["status"])

                solicitacao.status = (
                    SolicitacaoReagendamento.StatusSolicitacao.RECUSADO
                )
                solicitacao.resolvido_em = timezone.now()
                solicitacao.save(update_fields=["status", "resolvido_em"])