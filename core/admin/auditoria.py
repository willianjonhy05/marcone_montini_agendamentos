from django.contrib import admin

from ..models import RegistroAcaoPainel


@admin.register(RegistroAcaoPainel)
class RegistroAcaoPainelAdmin(admin.ModelAdmin):
    list_display = ("criado_em", "usuario", "acao", "descricao")
    list_filter = ("acao",)
    search_fields = ("descricao", "usuario__nome_completo")
    readonly_fields = ("usuario", "acao", "descricao", "criado_em")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
