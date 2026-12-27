import re

from django import forms
from django.urls import reverse_lazy
from django.utils import timezone

from ..documentos_legais import (
    VERSAO_ACEITE_TERMOS,
    VERSAO_CONSENTIMENTO_DADOS,
    format_html_lazy,
)


def cpf_valido(cpf: str) -> bool:
    """Valida os dígitos verificadores do CPF (só dígitos)."""
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(
            int(cpf[i]) * (tamanho + 1 - i) for i in range(tamanho)
        )
        digito = (soma * 10) % 11
        if digito == 10:
            digito = 0
        if digito != int(cpf[tamanho]):
            return False
    return True
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm, PasswordChangeForm

from ..models import FichaAnamnese, Usuario


class CadastroClienteForm(UserCreationForm):
    """Formulário de autocadastro exclusivo para usuários do tipo CLIENTE."""

    cpf = forms.CharField(
        max_length=14,
        required=True,
        label="CPF",
        help_text="Necessário para emissão da cobrança Pix.",
        widget=forms.TextInput(
            attrs={
                "placeholder": "000.000.000-00",
                "inputmode": "numeric",
                "autocomplete": "off",
                "maxlength": "14",
                "data-mascara": "cpf",
            }
        ),
    )
    telefone = forms.CharField(
        max_length=20,
        required=True,
        label="WhatsApp / Telefone",
        widget=forms.TextInput(
            attrs={
                "type": "tel",
                "placeholder": "(86) 99999-9999",
                "inputmode": "numeric",
                "autocomplete": "tel",
                "maxlength": "15",
                "data-mascara": "telefone",
            }
        ),
    )
    data_nascimento = forms.DateField(
        required=False,
        label="Data de nascimento (opcional)",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    consentimento_dados = forms.BooleanField(
        required=True,
        label=format_html_lazy(
            "Autorizo o uso dos meus dados (nome, e-mail, WhatsApp e CPF) "
            "para agendamento e emissão da cobrança Pix, conforme a "
            '<a href="{}" target="_blank" rel="noopener">'
            "Política de Privacidade</a>. "
            "O CPF é usado só para a cobrança e não é exibido publicamente.",
            reverse_lazy("politica_privacidade"),
        ),
        error_messages={
            "required": "É necessário autorizar o uso dos dados para continuar."
        },
    )
    aceite_termos = forms.BooleanField(
        required=True,
        label=format_html_lazy(
            "Li e aceito os "
            '<a href="{}" target="_blank" rel="noopener">Termos de Uso</a>, '
            "incluindo o sinal de 50% via Pix com a taxa acrescida ao "
            "valor e as regras de reagendamento.",
            reverse_lazy("termos_uso"),
        ),
        error_messages={
            "required": "É necessário aceitar os Termos de Uso para continuar."
        },
    )

    class Meta:
        model = Usuario
        fields = (
            "nome_completo",
            "email",
            "telefone",
            "cpf",
            "data_nascimento",
            "password1",
            "password2",
        )
        labels = {
            "nome_completo": "Nome completo",
            "email": "E-mail",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "form-control")
        self.fields["nome_completo"].widget.attrs.setdefault("placeholder", "Seu nome completo")
        self.fields["nome_completo"].widget.attrs.setdefault("autocomplete", "name")
        self.fields["email"].widget.attrs.setdefault("placeholder", "seu@email.com")
        self.fields["email"].widget.attrs.setdefault("autocomplete", "email")
        self.fields["email"].widget.attrs.setdefault("autocapitalize", "none")
        self.fields["email"].widget.attrs.setdefault("autocorrect", "off")
        self.fields["email"].widget.attrs.setdefault("spellcheck", "false")
        self.fields["password1"].widget.attrs.setdefault("placeholder", "Crie uma senha segura")
        self.fields["password1"].widget.attrs.setdefault("autocomplete", "new-password")
        self.fields["password2"].widget.attrs.setdefault("placeholder", "Repita a senha")
        self.fields["password2"].widget.attrs.setdefault("autocomplete", "new-password")
        # Garante maxlength visual exato para "(XX) XXXXX-XXXX" mesmo com max_length=20 no field.
        self.fields["telefone"].widget.attrs["maxlength"] = "15"

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if Usuario.objects.filter(email=email).exists():
            raise forms.ValidationError("Este e-mail já está cadastrado.")
        return email

    def clean_cpf(self):
        cpf = re.sub(r"\D", "", self.cleaned_data.get("cpf", ""))
        if not cpf_valido(cpf):
            raise forms.ValidationError("Informe um CPF válido.")
        if Usuario.objects.filter(cpf=cpf).exists():
            raise forms.ValidationError("Este CPF já está cadastrado.")
        return cpf

    def clean_telefone(self):
        telefone = re.sub(r"\D", "", self.cleaned_data.get("telefone", ""))
        if len(telefone) not in (10, 11):
            raise forms.ValidationError(
                "Informe um telefone válido com DDD (10 ou 11 dígitos)."
            )
        return telefone

    def _gerar_username_unico(self, email: str) -> str:
        base = email.split("@")[0][:20]
        username = base
        contador = 1
        while Usuario.objects.filter(username=username).exists():
            username = f"{base}{contador}"
            contador += 1
        return username

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.tipo = Usuario.TipoUsuario.CLIENTE
        usuario.username = self._gerar_username_unico(usuario.email)
        agora = timezone.now()
        usuario.consentimento_dados_em = agora
        usuario.consentimento_dados_versao = VERSAO_CONSENTIMENTO_DADOS
        usuario.aceite_termos_em = agora
        usuario.aceite_termos_versao = VERSAO_ACEITE_TERMOS
        if commit:
            usuario.save()
            FichaAnamnese.objects.get_or_create(usuario=usuario)
        return usuario


class LoginForm(forms.Form):
    """Formulário de login utilizando e-mail e senha."""

    email = forms.EmailField(
        label="E-mail",
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "seu@email.com",
                "autocomplete": "email",
                "autocapitalize": "none",
                "autocorrect": "off",
                "spellcheck": "false",
            }
        ),
    )
    password = forms.CharField(
        label="Senha",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Sua senha",
                "autocomplete": "current-password",
            }
        ),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.usuario_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get("email", "").strip().lower()
        password = cleaned_data.get("password")

        if email and password:
            usuario = authenticate(
                self.request,
                username=email,
                password=password,
            )
            if usuario is None:
                raise forms.ValidationError("E-mail ou senha inválidos.")
            if not usuario.is_active:
                raise forms.ValidationError("Esta conta está desativada.")
            self.usuario_cache = usuario

        return cleaned_data

    def get_user(self):
        return self.usuario_cache


class TrocarSenhaForm(PasswordChangeForm):
    """Formulário de alteração de senha com estilização semântica."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "form-control")
        self.fields["old_password"].widget.attrs.setdefault("autocomplete", "current-password")
        self.fields["old_password"].widget.attrs.setdefault("placeholder", "Sua senha atual")
        self.fields["new_password1"].widget.attrs.setdefault("autocomplete", "new-password")
        self.fields["new_password1"].widget.attrs.setdefault("placeholder", "Nova senha")
        self.fields["new_password2"].widget.attrs.setdefault("autocomplete", "new-password")
        self.fields["new_password2"].widget.attrs.setdefault("placeholder", "Repita a nova senha")