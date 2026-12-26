from django.core.exceptions import ValidationError
from django.db import models


class DisponibilidadePadrao(models.Model):
    """Grade semanal recorrente de atendimento."""

    class DiaSemana(models.IntegerChoices):
        SEGUNDA = 0, "Segunda-feira"
        TERCA = 1, "Terça-feira"
        QUARTA = 2, "Quarta-feira"
        QUINTA = 3, "Quinta-feira"
        SEXTA = 4, "Sexta-feira"
        SABADO = 5, "Sábado"
        DOMINGO = 6, "Domingo"

    dia_semana = models.IntegerField(choices=DiaSemana.choices)
    hora_inicio = models.TimeField()
    hora_fim = models.TimeField()
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Disponibilidade Padrão"
        verbose_name_plural = "Disponibilidades Padrão"
        ordering = ["dia_semana", "hora_inicio"]

    def clean(self):
        if self.hora_inicio >= self.hora_fim:
            raise ValidationError(
                "O horário de início deve ser anterior ao horário de término."
            )

    def __str__(self):
        return (
            f"{self.get_dia_semana_display()}: "
            f"{self.hora_inicio:%H:%M} às {self.hora_fim:%H:%M}"
        )


class BloqueioAgenda(models.Model):
    """Feriados, folgas ou imprevistos pontuais que fecham a agenda."""

    data_inicio = models.DateField()
    data_fim = models.DateField()
    hora_inicio = models.TimeField(
        null=True,
        blank=True,
        help_text="Deixe em branco para bloquear o dia inteiro.",
    )
    hora_fim = models.TimeField(
        null=True,
        blank=True,
        help_text="Deixe em branco para bloquear o dia inteiro.",
    )
    motivo = models.CharField(max_length=150, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Bloqueio de Agenda"
        verbose_name_plural = "Bloqueios de Agenda"
        ordering = ["-data_inicio"]

    def clean(self):
        if self.data_inicio > self.data_fim:
            raise ValidationError(
                "A data de início não pode ser posterior à data de término."
            )
        if bool(self.hora_inicio) != bool(self.hora_fim):
            raise ValidationError(
                "Preencha tanto a hora de início quanto a hora de término, "
                "ou deixe ambas em branco para bloquear o dia inteiro."
            )
        if self.hora_inicio and self.hora_fim and self.hora_inicio >= self.hora_fim:
            raise ValidationError(
                "A hora de início deve ser anterior à hora de término."
            )

    def __str__(self):
        return f"Bloqueio {self.data_inicio} a {self.data_fim} ({self.motivo})"

class TravaAgenda(models.Model):
    """Linha única usada como trava transacional da agenda.

    Toda reserva/confirmação que ocupa horário passa por
    ``core.services.agenda.trava_agenda()``, que bloqueia esta linha
    (``select_for_update`` no PostgreSQL; escrita que serializa no SQLite)
    antes de reverificar disponibilidade e gravar. Isso fecha a corrida
    de double-booking entre dois clientes no mesmo slot.
    """

    contador = models.PositiveBigIntegerField(default=0)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Trava de Agenda"
        verbose_name_plural = "Trava de Agenda"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return "Trava de agenda (singleton)"
