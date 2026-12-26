from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Roda todos os seeds na ordem: categorias, serviços e agenda."

    def handle(self, *args, **options):
        call_command("seed_categorias")
        call_command("seed_servicos")
        call_command("seed_agenda")
        self.stdout.write(self.style.SUCCESS("Seeds concluídos."))
