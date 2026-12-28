import re

from django import forms
from django.urls import reverse_lazy
from django.utils import timezone

from ..documentos_legais import VERSAO_CONSENTIMENTO_SAUDE, format_html_lazy
from ..models import (
    FichaAnamnese,
    ItemAgendamento,
    SolicitacaoReagendamento,
    Usuario,
)


class EditarPerfilClienteForm(forms.ModelForm):
    """Permite ao cliente atualizar seus dados (e-mail e CPF ficam bloqueados)."""

    class Meta:
        model = Usuario
        fields = ("nome_completo", "telefone", "data_nascimento")
        labels = {
            "nome_completo": "Nome completo",
            "telefone": "WhatsApp / Telefone",
            "data_nascimento": "Data de nascimento",
        }
        widgets = {
            "nome_completo": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Seu nome completo",
                    "autocomplete": "name",
                }
            ),
            "telefone": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "type": "tel",
                    "placeholder": "(86) 99999-9999",
                    "inputmode": "tel",
                    "autocomplete": "tel",
                }
            ),
            "data_nascimento": forms.DateInput(
                attrs={"class": "form-control", "type": "date"},
                format="%Y-%m-%d",
            ),
        }

    def clean_telefone(self):
        telefone = re.sub(r"\D", "", self.cleaned_data.get("telefone", ""))
        if len(telefone) not in (10, 11):
            raise forms.ValidationError(
                "Informe um telefone válido com DDD (10 ou 11 dígitos)."
            )
        return telefone


class FichaAnamneseForm(forms.ModelForm):
    """Ficha de saúde com consentimento específico (dado sensível, LGPD)."""

    consentimento_saude = forms.BooleanField(
        required=True,
        label=format_html_lazy(
            "Autorizo o registro destas informações de saúde apenas para "
            "segurança do atendimento, conforme a "
            '<a href="{}" target="_blank" rel="noopener">'
            "Política de Privacidade</a>. "
            "Elas não são exibidas publicamente nem compartilhadas com "
            "terceiros.",
            reverse_lazy("politica_privacidade"),
        ),
        error_messages={
            "required": (
                "É necessário autorizar o registro das informações de "
                "saúde para salvar a ficha."
            )
        },
    )

    class Meta:
        model = FichaAnamnese
        fields = (
            "gestante",
            "hipertenso",
            "possui_lesao_ou_protese",
            "descricao_lesao_ou_protese",
            "alergia_oleos_ou_cremes",
            "descricao_alergias",
            "problemas_circulatorios",
            "observacoes_gerais",
        )
        labels = {
            "gestante": "Gestante?",
            "hipertenso": "Hipertenso(a)?",
            "possui_lesao_ou_protese": "Possui lesão recente ou prótese?",
            "descricao_lesao_ou_protese": "Se sim, qual lesão ou prótese?",
            "alergia_oleos_ou_cremes": "Possui alergia a óleos ou cremes?",
            "descricao_alergias": "Se sim, quais alergias?",
            "problemas_circulatorios": "Possui problemas circulatórios?",
            "observacoes_gerais": "Outras observações de saúde",
        }
        widgets = {
            "descricao_lesao_ou_protese": forms.Textarea(
                attrs={"class": "form-control", "rows": 2}
            ),
            "descricao_alergias": forms.Textarea(
                attrs={"class": "form-control", "rows": 2}
            ),
            "observacoes_gerais": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.CheckboxInput):
                campo.widget.attrs.setdefault("class", "form-check-input")

    def save(self, commit=True):
        ficha = super().save(commit=False)
        ficha.consentimento_em = timezone.now()
        ficha.consentimento_versao = VERSAO_CONSENTIMENTO_SAUDE
        if commit:
            ficha.save()
        return ficha


class AdicionarServicoForm(forms.ModelForm):
    """Seleciona data/hora e observação para um serviço."""

    data_hora_inicio = forms.DateTimeField(
        label="Data e horário desejados",
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"}
        ),
    )

    class Meta:
        model = ItemAgendamento
        fields = ("data_hora_inicio", "observacao_cliente")
        labels = {
            "observacao_cliente": "Observação para este serviço (opcional)",
        }
        widgets = {
            "observacao_cliente": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Ex.: foco em dores no ombro direito...",
                }
            ),
        }


class SolicitarReagendamentoForm(forms.ModelForm):
    """Formulário para o cliente solicitar nova data/hora de um agendamento."""

    nova_data_hora_inicio = forms.DateTimeField(
        label="Nova data e horário desejados",
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"}
        ),
    )

    class Meta:
        model = SolicitacaoReagendamento
        fields = ("nova_data_hora_inicio", "motivo")
        labels = {
            "motivo": "Motivo do reagendamento",
        }
        widgets = {
            "motivo": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Explique brevemente o motivo da troca...",
                }
            ),
        }