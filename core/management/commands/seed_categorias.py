from django.core.management.base import BaseCommand
from django.utils.text import slugify

from core.models import CategoriaServico

CATEGORIAS = [
    {"nome": "Relaxantes", "ordem_exibicao": 1},
    {"nome": "Alívio de tensões", "ordem_exibicao": 2},
    {"nome": "Head Spa terapêutico", "ordem_exibicao": 3},
    {"nome": "Terapias quentes", "ordem_exibicao": 4},
]


class Command(BaseCommand):
    help = "Cadastra ou atualiza as categorias de serviços do Marcone Montini."

    def handle(self, *args, **options):
        criadas = 0
        atualizadas = 0

        for dados in CATEGORIAS:
            slug = slugify(dados["nome"])
            _, created = CategoriaServico.objects.update_or_create(
                slug=slug,
                defaults={
                    "nome": dados["nome"],
                    "ordem_exibicao": dados["ordem_exibicao"],
                    "ativo": True,
                },
            )
            if created:
                criadas += 1
            else:
                atualizadas += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Categorias processadas: {criadas} criada(s), "
                f"{atualizadas} atualizada(s)."
            )
        )