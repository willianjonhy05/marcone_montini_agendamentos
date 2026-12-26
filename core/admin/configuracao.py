from django.contrib import admin
from django.utils.html import format_html

from ..models import ConfiguracaoSistema


@admin.register(ConfiguracaoSistema)
class ConfiguracaoSistemaAdmin(admin.ModelAdmin):
    list_display = (
        "nome_profissional",
        "instagram_arroba",
        "whatsapp_contato",
        "tempo_expiracao_pix_minutos",
        "buffer_higienizacao_minutos",
        "antecedencia_minima_reagendamento_horas",
    )
    readonly_fields = ("link_whatsapp", "foto_preview")
    fieldsets = (
        (
            "Regras de Agendamento e Pix",
            {
                "fields": (
                    "tempo_expiracao_pix_minutos",
                    "buffer_higienizacao_minutos",
                    "antecedencia_minima_reagendamento_horas",
                )
            },
        ),
        (
            "Perfil do Profissional (Landing Page)",
            {
                "fields": (
                    "nome_profissional",
                    "foto",
                    "foto_preview",
                    "biografia",
                )
            },
        ),
        (
            "Redes Sociais e Contato",
            {
                "fields": (
                    "instagram_arroba",
                    "instagram_url",
                    "whatsapp_contato",
                    "whatsapp_url",
                    "link_whatsapp",
                )
            },
        ),
        (
            "Localização",
            {
                "fields": (
                    "endereco",
                    "google_maps_url",
                )
            },
        ),
    )

    @admin.display(description="Pré-visualização da foto")
    def foto_preview(self, obj):
        if not obj.foto:
            return "Sem foto cadastrada."
        return format_html(
            '<img src="{}" alt="Foto do profissional" '
            'style="max-height: 160px; border-radius: 8px;" />',
            obj.foto.url,
        )

    def has_add_permission(self, request):
        return not ConfiguracaoSistema.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False