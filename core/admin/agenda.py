from django.contrib import admin

from ..models import BloqueioAgenda, DisponibilidadePadrao


@admin.register(DisponibilidadePadrao)
class DisponibilidadePadraoAdmin(admin.ModelAdmin):
    list_display = ("dia_semana", "hora_inicio", "hora_fim", "ativo")
    list_filter = ("dia_semana", "ativo")
    list_editable = ("ativo",)


@admin.register(BloqueioAgenda)
class BloqueioAgendaAdmin(admin.ModelAdmin):
    list_display = (
        "data_inicio",
        "data_fim",
        "hora_inicio",
        "hora_fim",
        "motivo",
    )
    list_filter = ("data_inicio", "data_fim")
    search_fields = ("motivo",)