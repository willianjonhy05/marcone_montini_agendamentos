"""Testes do painel do profissional (superusuário)."""

from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    BloqueioAgenda,
    CategoriaServico,
    ConfiguracaoSistema,
    DisponibilidadePadrao,
    FichaAnamnese,
    ItemAgendamento,
    Pagamento,
    Pedido,
    RegistroAcaoPainel,
    Servico,
    SolicitacaoReagendamento,
    Usuario,
)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PainelProfissionalTest(TestCase):
    def setUp(self):
        config = ConfiguracaoSistema.obter()
        config.buffer_higienizacao_minutos = 15
        config.save()
        for dia in range(7):
            DisponibilidadePadrao.objects.create(
                dia_semana=dia, hora_inicio=time(8, 0), hora_fim=time(19, 0)
            )
        self.categoria = CategoriaServico.objects.create(nome="Relaxantes")
        self.servico = Servico.objects.create(
            categoria=self.categoria,
            nome="Massagem Relaxante",
            preco=Decimal("120.00"),
            duracao_minutos=60,
            descricao="Relaxante",
        )
        self.marcone = Usuario.objects.create_superuser(
            username="marcone",
            email="marcone@exemplo.com",
            password="senha-forte-123",
            nome_completo="Marcone Montini",
            telefone="(86) 98185-0719",
            tipo=Usuario.TipoUsuario.PROFISSIONAL,
        )
        self.cliente = Usuario.objects.create_user(
            username="ana",
            email="ana@exemplo.com",
            password="senha-forte-123",
            nome_completo="Ana Cliente",
            telefone="(86) 99999-0000",
        )
        FichaAnamnese.objects.create(
            usuario=self.cliente,
            hipertenso=True,
            consentimento_em=timezone.now(),
            consentimento_versao="privacidade-1.0",
        )
        # Agendamento confirmado amanhã às 10h (horário local).
        amanha = timezone.localdate() + timedelta(days=1)
        self.inicio = timezone.make_aware(
            timezone.datetime.combine(amanha, time(10, 0))
        )
        self.pedido = Pedido.objects.create(
            cliente=self.cliente,
            valor_total=Decimal("120.00"),
            valor_sinal=Decimal("60.00"),
            status=Pedido.StatusPedido.PAGO_PARCIAL,
        )
        self.item = ItemAgendamento.objects.create(
            pedido=self.pedido,
            servico=self.servico,
            data_hora_inicio=self.inicio,
            preco_no_momento=Decimal("120.00"),
            status=ItemAgendamento.StatusItem.CONFIRMADO,
        )
        self.sinal = Pagamento.objects.create(
            pedido=self.pedido,
            tipo=Pagamento.TipoPagamento.SINAL_PIX,
            valor=Decimal("61.16"),
            valor_sinal_liquido=Decimal("60.00"),
            valor_taxa=Decimal("1.16"),
            status=Pagamento.StatusPagamento.PAGO,
            pago_em=timezone.now(),
        )

    def logar_marcone(self):
        self.client.force_login(self.marcone)

    # --- Permissão ---------------------------------------------------------
    def test_anonimo_vai_para_login(self):
        resposta = self.client.get(reverse("painel_dashboard"))
        self.assertEqual(resposta.status_code, 302)
        self.assertIn("/autenticacao/login/", resposta.url)

    def test_cliente_logado_recebe_403(self):
        self.client.force_login(self.cliente)
        for nome in [
            "painel_dashboard",
            "painel_agenda_dia",
            "painel_clientes",
            "painel_configuracao",
            "painel_servicos",
        ]:
            self.assertEqual(self.client.get(reverse(nome)).status_code, 403, nome)
        resposta = self.client.get(
            reverse("painel_cliente_anamnese", args=[self.cliente.pk])
        )
        self.assertEqual(resposta.status_code, 403)

    def test_superusuario_acessa_telas_principais(self):
        self.logar_marcone()
        for nome in [
            "painel_dashboard",
            "painel_agenda_dia",
            "painel_agenda_semana",
            "painel_disponibilidades",
            "painel_bloqueios",
            "painel_categorias",
            "painel_servicos",
            "painel_clientes",
            "painel_configuracao",
            "painel_solicitacoes",
            "painel_tratamento_manual",
            "painel_auditoria",
        ]:
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200, nome)

    # --- Agenda ------------------------------------------------------------
    def test_agenda_dia_mostra_cliente_e_sinal(self):
        self.logar_marcone()
        dia = timezone.localtime(self.inicio).date().isoformat()
        resposta = self.client.get(reverse("painel_agenda_dia"), {"data": dia})
        self.assertContains(resposta, "Ana Cliente")
        self.assertContains(resposta, "pago")

    def test_agenda_csv_sem_dado_de_saude(self):
        self.logar_marcone()
        dia = timezone.localtime(self.inicio).date().isoformat()
        resposta = self.client.get(reverse("painel_agenda_csv"), {"data": dia})
        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.content.decode()
        self.assertIn("Ana Cliente", corpo)
        self.assertNotIn("hipertenso", corpo.lower())

    def test_concluir_registra_restante_e_falta_vira_credito(self):
        self.logar_marcone()
        self.client.post(
            reverse("painel_concluir", args=[self.item.pk]),
            {"metodo_restante": "DINHEIRO"},
        )
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, ItemAgendamento.StatusItem.CONCLUIDO)
        restante = Pagamento.objects.get(
            pedido=self.pedido, tipo=Pagamento.TipoPagamento.RESTANTE_PRESENCIAL
        )
        self.assertEqual(restante.valor, Decimal("60.00"))
        self.assertEqual(restante.metodo, "DINHEIRO")

        self.item.status = ItemAgendamento.StatusItem.CONFIRMADO
        self.item.save(update_fields=["status"])
        self.client.post(reverse("painel_falta", args=[self.item.pk]))
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, ItemAgendamento.StatusItem.NO_SHOW)
        self.assertTrue(self.item.pode_solicitar_reagendamento)

    # --- Reagendar / cancelar ----------------------------------------------
    def test_reagendar_respeita_conflito_e_move_quando_livre(self):
        self.logar_marcone()
        # Outro item ocupando amanhã 14h.
        outro_pedido = Pedido.objects.create(
            cliente=self.cliente, status=Pedido.StatusPedido.PAGO_PARCIAL
        )
        ItemAgendamento.objects.create(
            pedido=outro_pedido,
            servico=self.servico,
            data_hora_inicio=self.inicio + timedelta(hours=4),
            preco_no_momento=Decimal("120.00"),
            status=ItemAgendamento.StatusItem.CONFIRMADO,
        )
        dia = timezone.localtime(self.inicio).date().isoformat()
        self.client.post(
            reverse("painel_reagendar", args=[self.item.pk]),
            {"data": dia, "hora": "14:00"},
        )
        self.item.refresh_from_db()
        self.assertEqual(
            timezone.localtime(self.item.data_hora_inicio).time(), time(10, 0)
        )
        self.client.post(
            reverse("painel_reagendar", args=[self.item.pk]),
            {"data": dia, "hora": "16:00", "motivo": "Pedido da cliente"},
        )
        self.item.refresh_from_db()
        self.assertEqual(
            timezone.localtime(self.item.data_hora_inicio).time(), time(16, 0)
        )
        self.assertTrue(
            SolicitacaoReagendamento.objects.filter(
                item_agendamento=self.item,
                solicitado_por="PROFISSIONAL",
                status="APROVADO",
            ).exists()
        )

    def test_cancelar_manda_sinal_para_tratamento_manual(self):
        self.logar_marcone()
        self.client.post(
            reverse("painel_cancelar", args=[self.item.pk]),
            {"motivo": "Imprevisto do profissional"},
        )
        self.item.refresh_from_db()
        self.sinal.refresh_from_db()
        self.assertEqual(self.item.status, ItemAgendamento.StatusItem.CANCELADO)
        self.assertEqual(self.item.motivo_cancelamento, "Imprevisto do profissional")
        self.assertEqual(
            self.sinal.status, Pagamento.StatusPagamento.TRATAMENTO_MANUAL
        )
        self.assertTrue(
            RegistroAcaoPainel.objects.filter(acao="cancelar_agendamento").exists()
        )

    def test_aprovar_e_recusar_solicitacao_do_cliente(self):
        self.logar_marcone()
        solicitacao = SolicitacaoReagendamento.objects.create(
            item_agendamento=self.item,
            nova_data_hora_inicio=self.inicio + timedelta(hours=3),
        )
        self.item.status = ItemAgendamento.StatusItem.EM_REAGENDAMENTO
        self.item.save(update_fields=["status"])
        self.client.post(
            reverse("painel_aprovar_reagendamento", args=[solicitacao.pk])
        )
        solicitacao.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(solicitacao.status, "APROVADO")
        self.assertEqual(
            timezone.localtime(self.item.data_hora_inicio).time(), time(13, 0)
        )

        outra = SolicitacaoReagendamento.objects.create(
            item_agendamento=self.item,
            nova_data_hora_inicio=self.inicio + timedelta(hours=6),
        )
        self.item.status = ItemAgendamento.StatusItem.EM_REAGENDAMENTO
        self.item.save(update_fields=["status"])
        self.client.post(
            reverse("painel_recusar_reagendamento", args=[outra.pk]),
            {"resposta": "Sem vaga nesse horário"},
        )
        outra.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(outra.status, "RECUSADO")
        self.assertEqual(self.item.status, ItemAgendamento.StatusItem.CONFIRMADO)

    def test_resolver_tratamento_manual(self):
        self.logar_marcone()
        self.sinal.status = Pagamento.StatusPagamento.TRATAMENTO_MANUAL
        self.sinal.save(update_fields=["status"])
        self.client.post(
            reverse("painel_resolver_manual", args=[self.sinal.pk]),
            {"desfecho": "REEMBOLSADO", "observacao": "Pix devolvido"},
        )
        self.sinal.refresh_from_db()
        self.assertEqual(self.sinal.status, Pagamento.StatusPagamento.ESTORNADO)
        self.assertEqual(self.sinal.resolvido_por, self.marcone)
        self.assertIn("Reembolsei", self.sinal.resolucao_manual)

    # --- CRUDs ---------------------------------------------------------------
    def test_crud_disponibilidade_com_sobreposicao_barrada(self):
        self.logar_marcone()
        resposta = self.client.post(
            reverse("painel_disponibilidade_nova"),
            {"dia_semana": 0, "hora_inicio": "09:00", "hora_fim": "12:00", "ativo": "on"},
        )
        self.assertEqual(resposta.status_code, 200)  # form com erro
        self.assertContains(resposta, "bate com outra faixa")
        self.client.post(
            reverse("painel_disponibilidade_nova"),
            {"dia_semana": 0, "hora_inicio": "19:00", "hora_fim": "21:00", "ativo": "on"},
        )
        faixa = DisponibilidadePadrao.objects.get(hora_inicio=time(19, 0))
        self.client.post(
            reverse("painel_disponibilidade_editar", args=[faixa.pk]),
            {"dia_semana": 0, "hora_inicio": "19:00", "hora_fim": "20:00", "ativo": "on"},
        )
        faixa.refresh_from_db()
        self.assertEqual(faixa.hora_fim, time(20, 0))
        self.client.post(reverse("painel_disponibilidade_excluir", args=[faixa.pk]))
        self.assertFalse(DisponibilidadePadrao.objects.filter(pk=faixa.pk).exists())

    def test_bloqueio_avisa_conflito_e_nao_cancela_sozinho(self):
        self.logar_marcone()
        dia = timezone.localtime(self.inicio).date()
        dados = {
            "data_inicio": dia.isoformat(),
            "data_fim": dia.isoformat(),
            "hora_inicio": "",
            "hora_fim": "",
            "motivo": "Feriado",
        }
        resposta = self.client.post(reverse("painel_bloqueio_novo"), dados)
        self.assertContains(resposta, "Ana Cliente")
        self.assertFalse(BloqueioAgenda.objects.exists())
        dados["confirmar_conflito"] = "1"
        self.client.post(reverse("painel_bloqueio_novo"), dados)
        self.assertTrue(BloqueioAgenda.objects.exists())
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, ItemAgendamento.StatusItem.CONFIRMADO)

    def test_crud_categoria_e_servico_com_desativacao(self):
        self.logar_marcone()
        self.client.post(
            reverse("painel_categoria_nova"),
            {"nome": "Head Spa", "ordem_exibicao": 2, "ativo": "on"},
        )
        categoria = CategoriaServico.objects.get(nome="Head Spa")
        self.client.post(
            reverse("painel_servico_novo"),
            {
                "categoria": categoria.pk,
                "nome": "Head Spa Completo",
                "preco": "250.00",
                "duracao_minutos": 90,
                "descricao": "Completo",
                "ativo": "on",
                # exibir_publicamente desmarcado = só WhatsApp
            },
        )
        servico = Servico.objects.get(nome="Head Spa Completo")
        self.assertFalse(servico.exibir_publicamente)
        # Serviço com histórico: apagar vira desativar.
        self.client.post(reverse("painel_servico_excluir", args=[self.servico.pk]))
        self.servico.refresh_from_db()
        self.assertFalse(self.servico.ativo)
        # Categoria com serviços: apagar vira desativar.
        self.client.post(reverse("painel_categoria_excluir", args=[categoria.pk]))
        categoria.refresh_from_db()
        self.assertFalse(categoria.ativo)
        # Serviço sem histórico: apaga de verdade.
        self.client.post(reverse("painel_servico_excluir", args=[servico.pk]))
        self.assertFalse(Servico.objects.filter(pk=servico.pk).exists())

    def test_configuracao_edita_e_taxa_e_so_leitura(self):
        self.logar_marcone()
        resposta = self.client.get(reverse("painel_configuracao"))
        self.assertContains(resposta, "somente leitura")
        config = ConfiguracaoSistema.obter()
        self.client.post(
            reverse("painel_configuracao"),
            {
                "nome_profissional": "Marcone Montini",
                "biografia": "Massoterapeuta",
                "instagram_arroba": "@marconemontini",
                "instagram_url": "",
                "whatsapp_contato": "(86) 98185-0719",
                "whatsapp_url": "",
                "endereco": "Av. Dom Severino, 3116-A, Horto, Teresina/PI",
                "google_maps_url": "",
                "tempo_expiracao_pix_minutos": 20,
                "buffer_higienizacao_minutos": 10,
                "antecedencia_minima_reagendamento_horas": 12,
            },
        )
        config.refresh_from_db()
        self.assertEqual(config.tempo_expiracao_pix_minutos, 20)
        self.assertEqual(config.buffer_higienizacao_minutos, 10)

    # --- Clientes / busca / paginação ---------------------------------------
    def test_busca_e_paginacao_de_clientes(self):
        self.logar_marcone()
        for i in range(12):
            Usuario.objects.create_user(
                username=f"cliente{i}",
                email=f"cliente{i}@exemplo.com",
                password="senha-forte-123",
                nome_completo=f"Cliente {i:02d}",
                telefone=f"(86) 90000-{i:04d}",
            )
        resposta = self.client.get(reverse("painel_clientes"), {"q": "Ana"})
        self.assertContains(resposta, "Ana Cliente")
        self.assertNotContains(resposta, "Cliente 01")
        resposta = self.client.get(reverse("painel_clientes"))
        self.assertContains(resposta, "Página 1 de 2")
        resposta = self.client.get(reverse("painel_clientes"), {"pagina": 2})
        self.assertContains(resposta, "Página 2 de 2")

    def test_perfil_e_anamnese_do_cliente(self):
        self.logar_marcone()
        resposta = self.client.get(
            reverse("painel_cliente_detalhe", args=[self.cliente.pk])
        )
        self.assertContains(resposta, "Ana Cliente")
        self.assertContains(resposta, "Massagem Relaxante")
        resposta = self.client.get(
            reverse("painel_cliente_anamnese", args=[self.cliente.pk])
        )
        self.assertContains(resposta, "Hipertensão")
        self.assertTrue(
            RegistroAcaoPainel.objects.filter(acao="visualizar_anamnese").exists()
        )
