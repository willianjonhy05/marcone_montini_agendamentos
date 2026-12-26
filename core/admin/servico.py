from django.contrib import admin

from ..models import CategoriaServico, Servico


@admin.register(CategoriaServico)
class CategoriaServicoAdmin(admin.ModelAdmin):
    list_display = ("nome", "ordem_exibicao", "ativo")
    list_editable = ("ordem_exibicao", "ativo")
    search_fields = ("nome",)
    prepopulated_fields = {"slug": ("nome",)}


@admin.register(Servico)
class ServicoAdmin(admin.ModelAdmin):
    list_display = (
        "nome",
        "categoria",
        "preco",
        "duracao_minutos",
        "ativo",
        "exibir_publicamente",
    )
    list_filter = ("categoria", "ativo", "exibir_publicamente")
    list_editable = ("preco", "duracao_minutos", "ativo", "exibir_publicamente")
    search_fields = ("nome", "descricao")
    prepopulated_fields = {"slug": ("nome",)}