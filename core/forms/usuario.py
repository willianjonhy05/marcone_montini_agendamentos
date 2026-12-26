import re

from django import forms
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
        widget=forms.TextInput(attrs={"placeholder": "000.000.000-00"}),
    )
    telefone = forms.CharField(
        max_length=20,
        required=True,
        label="WhatsApp / Telefone",
        widget=forms.TextInput(attrs={"placeholder": "(86) 99999-9999"}),
    )
    data_nascimento = forms.DateField(
        required=False,
        label="Data de nascimento",
        widget=forms.DateInput(attrs={"type": "date"}),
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

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if Usuario.objects.filter(email=email).exists():
            raise forms.ValidationError("Este e-mail já está cadastrado.")
        return email

    def clean_cpf(self):
        cpf = re.sub(r"\D", "", self.cleaned_data.get("cpf", ""))
        if len(cpf) != 11:
            raise forms.ValidationError("Informe um CPF válido com 11 dígitos.")
        if cpf == cpf[0] * 11:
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
    """Formulário de alteração de senha com estilização Bootstrap."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "form-control")    