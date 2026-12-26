from django.contrib import admin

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
    readonly_fields = ("link_whatsapp",)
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

    def has_add_permission(self, request):
        return not ConfiguracaoSistema.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False