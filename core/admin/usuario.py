from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from ..models import FichaAnamnese, Usuario


class FichaAnamneseInline(admin.StackedInline):
    model = FichaAnamnese
    can_delete = False
    extra = 0
    verbose_name_plural = "Ficha de Anamnese"


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = (
        "nome_completo",
        "email",
        "telefone",
        "tipo",
        "is_active",
        "criado_em",
    )
    list_filter = ("tipo", "is_active", "is_staff")
    search_fields = ("nome_completo", "email", "telefone", "cpf")
    ordering = ("nome_completo",)
    readonly_fields = (
        "consentimento_dados_em",
        "consentimento_dados_versao",
        "aceite_termos_em",
        "aceite_termos_versao",
    )
    inlines = (FichaAnamneseInline,)

    fieldsets = (
        (None, {"fields": ("email", "username", "password")}),
        (
            "Dados Pessoais",
            {
                "fields": (
                    "nome_completo",
                    "telefone",
                    "cpf",
                    "data_nascimento",
                    "tipo",
                )
            },
        ),
        (
            "Permissões",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Consentimento LGPD e aceite dos Termos",
            {
                "fields": (
                    "consentimento_dados_em",
                    "consentimento_dados_versao",
                    "aceite_termos_em",
                    "aceite_termos_versao",
                )
            },
        ),
        ("Datas Importantes", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "username",
                    "nome_completo",
                    "telefone",
                    "cpf",
                    "tipo",
                    "password1",
                    "password2",
                ),
            },
        ),
    )


@admin.register(FichaAnamnese)
class FichaAnamneseAdmin(admin.ModelAdmin):
    list_display = (
        "usuario",
        "gestante",
        "hipertenso",
        "possui_lesao_ou_protese",
        "alergia_oleos_ou_cremes",
        "atualizado_em",
    )
    list_filter = (
        "gestante",
        "hipertenso",
        "possui_lesao_ou_protese",
        "alergia_oleos_ou_cremes",
        "problemas_circulatorios",
    )
    search_fields = ("usuario__nome_completo", "usuario__email")

    readonly_fields = ("consentimento_em", "consentimento_versao", "atualizado_em")
