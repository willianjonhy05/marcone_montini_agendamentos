"""Forms do painel do profissional (superusuário).

Rótulos em linguagem simples: quem usa é o Marcone, não um técnico.
"""

from django import forms
from django.db import models

from ..models import (
    BloqueioAgenda,
    CategoriaServico,
    ConfiguracaoSistema,
    DisponibilidadePadrao,
    Servico,
)

DATA_INPUT = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
HORA_INPUT = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")


class DisponibilidadePadraoForm(forms.ModelForm):
    class Meta:
        model = DisponibilidadePadrao
        fields = ["dia_semana", "hora_inicio", "hora_fim", "ativo"]
        labels = {
            "dia_semana": "Dia da semana",
            "hora_inicio": "Começa às",
            "hora_fim": "Termina às",
            "ativo": "Atendimento aberto neste horário",
        }
        widgets = {"hora_inicio": HORA_INPUT, "hora_fim": HORA_INPUT}

    def clean(self):
        dados = super().clean()
        inicio, fim = dados.get("hora_inicio"), dados.get("hora_fim")
        dia, ativo = dados.get("dia_semana"), dados.get("ativo")
        if inicio and fim and inicio >= fim:
            raise forms.ValidationError(
                "O horário de início precisa ser antes do horário de término."
            )
        if ativo and dia is not None and inicio and fim:
            sobrepostas = DisponibilidadePadrao.objects.filter(
                dia_semana=dia,
                ativo=True,
                hora_inicio__lt=fim,
                hora_fim__gt=inicio,
            )
            if self.instance.pk:
                sobrepostas = sobrepostas.exclude(pk=self.instance.pk)
            if sobrepostas.exists():
                outra = sobrepostas.first()
                raise forms.ValidationError(
                    f"Este horário bate com outra faixa já cadastrada "
                    f"({outra}). Ajuste os horários ou desative a outra faixa."
                )
        return dados


class BloqueioAgendaForm(forms.ModelForm):
    class Meta:
        model = BloqueioAgenda
        fields = ["data_inicio", "data_fim", "hora_inicio", "hora_fim", "motivo"]
        labels = {
            "data_inicio": "Do dia",
            "data_fim": "Até o dia",
            "hora_inicio": "Das (opcional)",
            "hora_fim": "Às (opcional)",
            "motivo": "Motivo (ex.: feriado, folga, imprevisto)",
        }
        help_texts = {
            "hora_inicio": "Deixe em branco para fechar o dia inteiro.",
            "hora_fim": "Deixe em branco para fechar o dia inteiro.",
        }
        widgets = {
            "data_inicio": DATA_INPUT,
            "data_fim": DATA_INPUT,
            "hora_inicio": HORA_INPUT,
            "hora_fim": HORA_INPUT,
            "motivo": forms.TextInput(attrs={"placeholder": "Ex.: Feriado municipal, folga pessoal…"}),
        }


class CategoriaServicoForm(forms.ModelForm):
    class Meta:
        model = CategoriaServico
        fields = ["nome", "ordem_exibicao", "ativo"]
        labels = {
            "nome": "Nome da categoria",
            "ordem_exibicao": "Ordem em que aparece",
            "ativo": "Categoria ativa",
        }


class ServicoForm(forms.ModelForm):
    class Meta:
        model = Servico
        fields = [
            "categoria",
            "nome",
            "preco",
            "duracao_minutos",
            "descricao",
            "imagem",
            "ativo",
            "exibir_publicamente",
        ]
        labels = {
            "categoria": "Categoria",
            "nome": "Nome do serviço",
            "preco": "Preço (R$)",
            "duracao_minutos": "Duração (minutos)",
            "descricao": "Descrição",
            "imagem": "Foto do serviço",
            "ativo": "Serviço ativo",
            "exibir_publicamente": "Aparece no site/catálogo online",
        }
        widgets = {
            "categoria": forms.Select(),
            "nome": forms.TextInput(attrs={"placeholder": "Ex.: Massagem Relaxante"}),
            "preco": forms.NumberInput(attrs={"inputmode": "decimal", "step": "0.01", "min": "0", "placeholder": "120.00"}),
            "duracao_minutos": forms.NumberInput(attrs={"inputmode": "numeric", "step": "5", "min": "10", "placeholder": "60"}),
            "descricao": forms.Textarea(attrs={"rows": 3, "placeholder": "Descreva brevemente o serviço e seus benefícios…"}),
        }
        help_texts = {
            "exibir_publicamente": (
                "Desmarcado = só aparece no catálogo do WhatsApp "
                "(ex.: terapias quentes)."
            ),
        }


class ConfiguracaoSistemaForm(forms.ModelForm):
    class Meta:
        model = ConfiguracaoSistema
        fields = [
            "nome_profissional",
            "foto",
            "biografia",
            "instagram_arroba",
            "instagram_url",
            "whatsapp_contato",
            "whatsapp_url",
            "endereco",
            "google_maps_url",
            "tempo_expiracao_pix_minutos",
            "buffer_higienizacao_minutos",
            "antecedencia_minima_reagendamento_horas",
        ]
        labels = {
            "nome_profissional": "Nome profissional",
            "foto": "Foto do profissional",
            "biografia": "Biografia",
            "instagram_arroba": "Instagram (@)",
            "instagram_url": "Link do Instagram",
            "whatsapp_contato": "WhatsApp (com DDD)",
            "whatsapp_url": "Link do WhatsApp (opcional)",
            "endereco": "Endereço",
            "google_maps_url": "Link do Google Maps",
            "tempo_expiracao_pix_minutos": (
                "Minutos que o horário fica reservado aguardando o Pix"
            ),
            "buffer_higienizacao_minutos": (
                "Intervalo de higienização entre atendimentos (minutos)"
            ),
            "antecedencia_minima_reagendamento_horas": (
                "Antecedência mínima para o cliente pedir reagendamento (horas)"
            ),
        }


class ReagendarForm(forms.Form):
    data = forms.DateField(label="Novo dia", widget=DATA_INPUT)
    hora = forms.TimeField(label="Novo horário", widget=HORA_INPUT)
    motivo = forms.CharField(
        label="Motivo (opcional)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class CancelarAgendamentoForm(forms.Form):
    motivo = forms.CharField(
        label="Motivo do cancelamento",
        widget=forms.Textarea(attrs={"rows": 2}),
        help_text="Fica registrado no histórico do agendamento.",
    )


class ResolverTratamentoManualForm(forms.Form):
    class Desfecho(models.TextChoices):
        REEMBOLSADO = "REEMBOLSADO", "Reembolsei o cliente"
        CREDITO = "CREDITO", "Virou crédito / reagendei o cliente"
        CONFIRMADO = "CONFIRMADO", "Pagamento válido — mantive o agendamento"
        OUTRO = "OUTRO", "Outro desfecho (descrever abaixo)"

    desfecho = forms.ChoiceField(label="O que foi feito", choices=Desfecho.choices)
    observacao = forms.CharField(
        label="Observação",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class RecusarReagendamentoForm(forms.Form):
    resposta = forms.CharField(
        label="Resposta para o cliente (opcional)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )
