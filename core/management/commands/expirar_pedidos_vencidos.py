from django.core.management.base import BaseCommand

from core.services.agenda import expirar_pedidos_vencidos


class Command(BaseCommand):
    help = (
        "Expira pedidos aguardando Pix vencidos e libera os horários. "
        "Agende no cron a cada poucos minutos em produção."
    )

    def handle(self, *args, **options):
        total = expirar_pedidos_vencidos()
        self.stdout.write(self.style.SUCCESS(f"{total} pedido(s) expirado(s)."))
