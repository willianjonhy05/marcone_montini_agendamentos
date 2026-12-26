from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from core.models import CategoriaServico, Servico

SERVICOS = [
    # 1. Relaxantes
    {
        "categoria": "Relaxantes",
        "nome": "Massagem Relaxante",
        "preco": Decimal("120.00"),
        "duracao_minutos": 45,
        "descricao": (
            "Movimentos suaves e ritmados para aliviar o estresse, relaxar o "
            "corpo e proporcionar sensação profunda de bem-estar."
        ),
    },
    {
        "categoria": "Relaxantes",
        "nome": "Relaxante Sensitive Premium",
        "preco": Decimal("150.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Movimentos mais intensos, voltados a relaxar o corpo e despertar "
            "os sentidos."
        ),
    },
    {
        "categoria": "Relaxantes",
        "nome": "Relaxante Toque Ardente",
        "preco": Decimal("189.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Relaxante com pegada quente e sensual, para aliviar dores e "
            "estresse com sensação profunda."
        ),
    },
    {
        "categoria": "Relaxantes",
        "nome": "Relaxante Profunda",
        "preco": Decimal("240.00"),
        "duracao_minutos": 90,
        "descricao": (
            "Para uma necessidade específica do corpo: alivia dores e estresse "
            "com toques mais sensoriais e relaxamento profundo."
        ),
    },
    {
        "categoria": "Relaxantes",
        "nome": "Ventosa e Relaxante Corpo Todo",
        "preco": Decimal("170.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Óleos essenciais e ventosas agindo enquanto a massagem relaxante "
            "é aplicada no corpo todo; leveza e relaxamento."
        ),
    },
    {
        "categoria": "Relaxantes",
        "nome": "Drenagem Linfática",
        "preco": Decimal("170.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Movimentos leves e direcionados para reduzir inchaço e retenção "
            "de líquidos, com sensação de leveza."
        ),
    },
    {
        "categoria": "Relaxantes",
        "nome": "Massagem Modeladora",
        "preco": Decimal("170.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Movimentos firmes e intensos para modelar o contorno corporal e "
            "estimular a circulação da região trabalhada."
        ),
    },
    {
        "categoria": "Relaxantes",
        "nome": "Thai Massagem",
        "preco": Decimal("189.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Massagem tailandesa com movimentos densos; indicada para quem "
            "pratica atividade física, libera tensões e devolve mobilidade às "
            "partes travadas."
        ),
    },
    # 2. Alívio de tensões
    {
        "categoria": "Alívio de tensões",
        "nome": "Seitai Quiropraxia (New Seitai)",
        "preco": Decimal("190.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Técnica de reequilíbrio corporal e alinhamento postural derivada "
            "da quiropraxia japonesa, com martelos e espátulas, seguida de "
            "massagem relaxante."
        ),
    },
    {
        "categoria": "Alívio de tensões",
        "nome": "Liberação Miofascial",
        "preco": Decimal("150.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Pressão controlada em pontos específicos para reduzir tensões, "
            "melhorar a mobilidade e aliviar a rigidez muscular."
        ),
    },
    {
        "categoria": "Alívio de tensões",
        "nome": "Ventosaterapia",
        "preco": Decimal("80.00"),
        "duracao_minutos": 40,
        "descricao": (
            "Ventosas para estimular a circulação local e auxiliar no alívio "
            "de tensões musculares."
        ),
    },
    # 3. Head Spa terapêutico
    {
        "categoria": "Head Spa terapêutico",
        "nome": "Head Spa Coreano",
        "preco": Decimal("170.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Ritual de bem-estar e terapia capilar: limpeza profunda do couro "
            "cabeludo, massagem facial e massagem relaxante em cabeça, pescoço "
            "e ombros."
        ),
    },
    {
        "categoria": "Head Spa terapêutico",
        "nome": "Head Max",
        "preco": Decimal("190.00"),
        "duracao_minutos": 60,
        "descricao": (
            "Ritual capilar com limpeza profunda do couro cabeludo, hidratação "
            "facial e massagem relaxante no corpo todo, incluindo pernas e pés."
        ),
    },
    # 4. Terapias quentes
    {
        "categoria": "Terapias quentes",
        "nome": "Tratamento Tântrica",
        "preco": Decimal("369.00"),  # CONFIRMAR preço vigente (R$ 369 vs R$ 280)
        "duracao_minutos": 60,  # CONFIRMAR duração
        "descricao": (
            "Processo integrativo de autoconhecimento com respiração "
            "consciente, meditação e toques corporais; trabalha estresse, "
            "bloqueios emocionais e a relação com o próprio corpo e o prazer."
        ),
    },
    {
        "categoria": "Terapias quentes",
        "nome": "Noru + Relaxante",
        "preco": Decimal("300.00"),
        "duracao_minutos": 60,  # CONFIRMAR duração
        "descricao": (
            "Massagem com deslizamento corporal, voltada a relaxamento "
            "profundo, prazer e conexão sensorial."
        ),
    },
    {
        "categoria": "Terapias quentes",
        "nome": "Massagem 4 Mãos",
        "preco": Decimal("489.00"),
        "duracao_minutos": 60,  # CONFIRMAR duração
        "descricao": (
            "Dois massoterapeutas em movimentos deslizantes combinados; "
            "sensação de duplo relaxamento muscular e estímulo corporal."
        ),
    },
]


class Command(BaseCommand):
    help = "Cadastra ou atualiza os serviços do Marcone Montini."

    def handle(self, *args, **options):
        categorias_map = {
            cat.nome: cat for cat in CategoriaServico.objects.all()
        }
        if not categorias_map:
            raise CommandError(
                "Nenhuma categoria encontrada. Execute primeiro: "
                "python manage.py seed_categorias"
            )

        criados = 0
        atualizados = 0

        for dados in SERVICOS:
            categoria = categorias_map.get(dados["categoria"])
            if not categoria:
                raise CommandError(
                    f"Categoria '{dados['categoria']}' não encontrada. "
                    "Execute: python manage.py seed_categorias"
                )

            slug = slugify(dados["nome"])
            # Terapias quentes nascem fora da vitrine pública (só WhatsApp).
            # Se o serviço já existe, o interruptor manual do admin é
            # preservado — rodar o seed de novo não reexpõe nem esconde.
            exibir = dados["categoria"] != "Terapias quentes"
            servico, created = Servico.objects.get_or_create(
                slug=slug,
                defaults={
                    "categoria": categoria,
                    "nome": dados["nome"],
                    "preco": dados["preco"],
                    "duracao_minutos": dados["duracao_minutos"],
                    "descricao": dados["descricao"],
                    "ativo": True,
                    "exibir_publicamente": exibir,
                },
            )
            if not created:
                servico.categoria = categoria
                servico.nome = dados["nome"]
                servico.preco = dados["preco"]
                servico.duracao_minutos = dados["duracao_minutos"]
                servico.descricao = dados["descricao"]
                servico.ativo = True
                servico.save()
            if created:
                criados += 1
            else:
                atualizados += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Serviços processados: {criados} criado(s), "
                f"{atualizados} atualizado(s)."
            )
        )