from datetime import time

from django.conf import settings
from django.core.management.base import BaseCommand

from core.models import ConfiguracaoSistema, DisponibilidadePadrao, TravaAgenda

# Grade conhecida: seg-sáb 8h-19h, dom 9h-14h (confirmar com o Marcone).
GRADE = [
    (0, time(8, 0), time(19, 0)),   # segunda
    (1, time(8, 0), time(19, 0)),   # terça
    (2, time(8, 0), time(19, 0)),   # quarta
    (3, time(8, 0), time(19, 0)),   # quinta
    (4, time(8, 0), time(19, 0)),   # sexta
    (5, time(8, 0), time(19, 0)),   # sábado
    (6, time(9, 0), time(14, 0)),   # domingo
]


class Command(BaseCommand):
    help = (
        "Semeia a grade semanal de atendimento, a configuração do sistema "
        "e a trava de agenda. Idempotente."
    )

    def handle(self, *args, **options):
        criadas = 0
        for dia, inicio, fim in GRADE:
            _, created = DisponibilidadePadrao.objects.get_or_create(
                dia_semana=dia,
                hora_inicio=inicio,
                hora_fim=fim,
                defaults={"ativo": True},
            )
            criadas += int(created)

        config = ConfiguracaoSistema.obter()
        # Expiração da reserva vem do ambiente (PIX_RESERVA_EXPIRACAO_MINUTOS).
        config.tempo_expiracao_pix_minutos = (
            settings.PIX_RESERVA_EXPIRACAO_MINUTOS
        )
        if not config.instagram_arroba:
            config.instagram_arroba = "@marconemontini"
        if not config.instagram_url:
            config.instagram_url = "https://www.instagram.com/marconemontini/"
        if not config.whatsapp_contato:
            config.whatsapp_contato = "(86) 98185-0719"
        if not config.endereco:
            config.endereco = "Av. Dom Severino, 3116-A, Horto, Teresina/PI"
        config.save()

        TravaAgenda.objects.get_or_create(pk=1)
        self.stdout.write(
            self.style.SUCCESS(
                f"Agenda semeada: {criadas} faixa(s) criada(s), "
                f"expiração do Pix em {config.tempo_expiracao_pix_minutos} min."
            )
        )
