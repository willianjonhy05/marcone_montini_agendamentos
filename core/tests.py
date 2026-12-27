import json
from datetime import time, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .documentos_legais import (
    VERSAO_ACEITE_TERMOS,
    VERSAO_CONSENTIMENTO_DADOS,
    VERSAO_CONSENTIMENTO_SAUDE,
    VERSAO_POLITICA_PRIVACIDADE,
    VERSAO_TERMOS_USO,
)
from .forms import CadastroClienteForm, FichaAnamneseForm
from .models import (
    CategoriaServico,
    ConfiguracaoSistema,
    DisponibilidadePadrao,
    EventoWebhook,
    FichaAnamnese,
    ItemAgendamento,
    Pagamento,
    Pedido,
    Servico,
    Usuario,
)
from .services.agenda import expirar_pedidos_vencidos, verificar_horario_disponivel
from .services.asaas import AsaasError, criar_cobranca_pix_asaas
from .services.pix import calcular_valores_pix

TOKEN_TESTE = "token-webhook-teste-com-mais-de-32-caracteres"


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    ASAAS_API_KEY="chave-teste",
    ASAAS_WEBHOOK_TOKEN=TOKEN_TESTE,
    ASAAS_WEBHOOK_RECONSULTAR=False,
    ASAAS_PIX_TAXA_FIXA="1.99",
)
class BaseAgendamentoTest(TestCase):
    def setUp(self):
        config = ConfiguracaoSistema.obter()
        config.tempo_expiracao_pix_minutos = 15
        config.buffer_higienizacao_minutos = 15
        config.save()
        for dia in range(7):
            DisponibilidadePadrao.objects.create(
                dia_semana=dia, hora_inicio=time(8, 0), hora_fim=time(19, 0)
            )
        self.categoria = CategoriaServico.objects.create(nome="Relaxantes")
        self.categoria_quente = CategoriaServico.objects.create(
            nome="Terapias quentes", ordem_exibicao=4
        )
        self.servico = Servico.objects.create(
            categoria=self.categoria,
            nome="Massagem Relaxante",
            preco=Decimal("120.00"),
            duracao_minutos=60,
            descricao="Relaxante.",
            exibir_publicamente=True,
        )
        self.servico_quente = Servico.objects.create(
            categoria=self.categoria_quente,
            nome="Tratamento Tântrica",
            preco=Decimal("369.00"),
            duracao_minutos=60,
            descricao="Quente.",
            exibir_publicamente=False,
        )
        self.cliente = self.criar_usuario("cliente@teste.com", "52998224725")
        self.outro = self.criar_usuario("outro@teste.com", "39053344705")
        base = timezone.localtime(timezone.now() + timedelta(days=7))
        self.horario = base.replace(hour=10, minute=0, second=0, microsecond=0)

    def criar_usuario(self, email, cpf):
        return Usuario.objects.create_user(
            username=email.split("@")[0],
            email=email,
            password="SenhaForte!2026",
            nome_completo="Cliente Teste",
            telefone="86988887777",
            cpf=cpf,
        )

    def criar_pedido(self, cliente=None, horario=None, status_item=None, expirado=False):
        cliente = cliente or self.cliente
        horario = horario or self.horario
        pedido = Pedido.objects.create(cliente=cliente, aceitou_termos=True)
        item = ItemAgendamento.objects.create(
            pedido=pedido,
            servico=self.servico,
            data_hora_inicio=horario,
            preco_no_momento=self.servico.preco,
            status=status_item or ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO,
        )
        pedido.recalcular_valores()
        if expirado:
            pedido.expira_em = timezone.now() - timedelta(minutes=1)
            pedido.save(update_fields=["expira_em"])
        valores = calcular_valores_pix(pedido.valor_total, pedido.valor_sinal)
        pagamento = Pagamento.objects.create(
            pedido=pedido,
            tipo=Pagamento.TipoPagamento.SINAL_PIX,
            gateway_id=f"pay_{pedido.pk}",
            valor=valores.valor_cobranca,
            valor_sinal_liquido=valores.valor_sinal,
            valor_taxa=valores.valor_taxa,
            status=Pagamento.StatusPagamento.PENDENTE,
            pix_copia_e_cola="000201pix-teste",
        )
        return pedido, item, pagamento

    def post_webhook(
        self, pagamento, valor_centavos=None, assinatura="valida",
        evento="PAYMENT_RECEIVED", evento_id=None,
    ):
        if valor_centavos is None:
            valor_centavos = int(pagamento.valor * 100)
        payload = {
            "id": evento_id or f"evt_{pagamento.pk}_{evento}",
            "event": evento,
            "payment": {
                "id": pagamento.gateway_id,
                "status": "RECEIVED",
                "value": valor_centavos / 100,
                "billingType": "PIX",
            },
        }
        headers = {}
        if assinatura == "valida":
            headers["HTTP_ASAAS_ACCESS_TOKEN"] = TOKEN_TESTE
        elif assinatura == "errada":
            headers["HTTP_ASAAS_ACCESS_TOKEN"] = "token-errado"
        return self.client.post(
            reverse("webhook_asaas"),
            data=json.dumps(payload),
            content_type="application/json",
            **headers,
        )

class TaxaPixTest(BaseAgendamentoTest):
    def test_exemplo_120_sinal_60_cobranca_6199(self):
        valores = calcular_valores_pix(Decimal("120.00"), Decimal("60.00"))
        self.assertEqual(valores.valor_cobranca, Decimal("61.99"))
        self.assertEqual(valores.valor_taxa, Decimal("1.99"))
        self.assertEqual(valores.valor_restante, Decimal("60.00"))

    def test_liquido_igual_ao_sinal(self):
        for total in ("80.00", "99.90", "120.00", "189.00", "369.00", "489.00"):
            total = Decimal(total)
            sinal = (total / 2).quantize(Decimal("0.01"))
            valores = calcular_valores_pix(total, sinal)
            liquido = valores.valor_cobranca - Decimal("1.99")
            self.assertEqual(liquido, sinal, total)

    def test_taxa_promocional_e_sem_taxa(self):
        valores = calcular_valores_pix(
            Decimal("100.00"), Decimal("50.00"), taxa_fixa=Decimal("0.99")
        )
        self.assertEqual(valores.valor_cobranca, Decimal("50.99"))
        valores = calcular_valores_pix(
            Decimal("100.00"), Decimal("50.00"), taxa_fixa=Decimal("0")
        )
        self.assertEqual(valores.valor_cobranca, Decimal("50.00"))
        self.assertEqual(valores.valor_taxa, Decimal("0.00"))

    @patch("core.services.asaas.requests.request")
    def test_cobranca_asaas_com_taxa_cliente_e_qrcode(self, requisitar):
        pedido, _, _ = self.criar_pedido()
        pedido.pagamentos.all().delete()

        def resposta(status, dados):
            mock = Mock(status_code=status, content=b"{}")
            mock.json.return_value = dados
            return mock

        requisitar.side_effect = [
            # POST /customers
            resposta(200, {"id": "cus_123", "cpfCnpj": "52998224725"}),
            # GET /payments?externalReference= (nada existente)
            resposta(200, {"data": []}),
            # POST /payments
            resposta(200, {
                "id": "pay_123", "status": "PENDING", "value": 61.99,
                "customer": "cus_123",
            }),
            # GET /payments/pay_123/pixQrCode
            resposta(200, {
                "encodedImage": "aW1hZ2Vt",
                "payload": "000201pix",
                "expirationDate": "2027-12-26 23:59:59",
            }),
        ]
        pagamento = criar_cobranca_pix_asaas(pedido)
        self.assertEqual(pagamento.valor, Decimal("61.99"))
        self.assertEqual(pagamento.valor_sinal_liquido, Decimal("60.00"))
        self.assertEqual(pagamento.valor_taxa, Decimal("1.99"))
        self.assertEqual(pagamento.gateway_id, "pay_123")
        self.assertEqual(pagamento.pix_copia_e_cola, "000201pix")
        self.assertTrue(
            pagamento.pix_qr_code_url.startswith("data:image/png;base64,")
        )
        chamadas = requisitar.call_args_list
        corpo_cliente = chamadas[0].kwargs["json"]
        self.assertTrue(corpo_cliente["notificationDisabled"])
        self.assertEqual(corpo_cliente["cpfCnpj"], "52998224725")
        corpo_cobranca = chamadas[2].kwargs["json"]
        self.assertEqual(corpo_cobranca["billingType"], "PIX")
        self.assertEqual(corpo_cobranca["value"], 61.99)
        self.assertEqual(corpo_cobranca["customer"], "cus_123")
        self.assertIn("access_token", chamadas[0].kwargs["headers"])
        # Customer guardado para reaproveitar; payload sem CPF.
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.asaas_customer_id, "cus_123")
        self.assertNotIn("52998224725", json.dumps(pagamento.payload_webhook))

    @patch("core.services.asaas.requests.request")
    def test_cliente_asaas_reaproveitado_sem_novo_cadastro(self, requisitar):
        pedido, _, _ = self.criar_pedido()
        pedido.pagamentos.all().delete()
        self.cliente.asaas_customer_id = "cus_existente"
        self.cliente.save(update_fields=["asaas_customer_id"])

        def resposta(dados):
            mock = Mock(status_code=200, content=b"{}")
            mock.json.return_value = dados
            return mock

        requisitar.side_effect = [
            resposta({"data": []}),
            resposta({"id": "pay_456", "status": "PENDING", "value": 61.99}),
            resposta({"encodedImage": "aW1hZ2Vt", "payload": "000201pix"}),
        ]
        criar_cobranca_pix_asaas(pedido)
        caminhos = [c.args[1] for c in requisitar.call_args_list]
        self.assertFalse(any(c.endswith("/customers") for c in caminhos))
        corpo = requisitar.call_args_list[1].kwargs["json"]
        self.assertEqual(corpo["customer"], "cus_existente")

    @patch("core.services.asaas.requests.request")
    def test_erro_asaas_mostra_detalhe_sanitizado(self, requisitar):
        pedido, _, _ = self.criar_pedido()
        pedido.pagamentos.all().delete()
        self.cliente.asaas_customer_id = "cus_existente"
        self.cliente.save(update_fields=["asaas_customer_id"])

        def resposta(status, dados):
            mock = Mock(status_code=status, content=b"{}")
            mock.json.return_value = dados
            return mock

        requisitar.side_effect = [
            resposta(200, {"data": []}),
            resposta(200, {"id": "pay_789", "status": "PENDING", "value": 61.99}),
            resposta(400, {"errors": [{
                "code": "invalid_action",
                "description": "Conta sem chave Pix para o CPF 529.982.247-25",
            }]}),
            # DELETE da cobrança sem QR Code (best effort)
            resposta(200, {"deleted": True, "id": "pay_789"}),
        ]
        with self.assertRaises(AsaasError) as ctx:
            criar_cobranca_pix_asaas(pedido)
        mensagem = str(ctx.exception)
        self.assertIn("400", mensagem)
        self.assertIn("invalid_action", mensagem)
        self.assertIn("chave Pix", mensagem)
        self.assertNotIn("529", mensagem)
        # Cobrança apagada: retry cria nova em vez de reaproveitar.
        metodos = [c.args[0] for c in requisitar.call_args_list]
        self.assertEqual(metodos[-1], "DELETE")
        self.assertFalse(pedido.pagamentos.exists())

class WebhookTest(BaseAgendamentoTest):
    def test_sem_token_recusa_e_nao_confirma(self):
        pedido, item, pagamento = self.criar_pedido()
        resposta = self.post_webhook(pagamento, assinatura="nenhuma")
        self.assertEqual(resposta.status_code, 401)
        pedido.refresh_from_db(); item.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.StatusPedido.AGUARDANDO_PAGAMENTO)
        self.assertEqual(item.status, ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO)
        self.assertTrue(
            EventoWebhook.objects.filter(autenticado=False).exists()
        )

    def test_token_errado_recusa(self):
        _, _, pagamento = self.criar_pedido()
        resposta = self.post_webhook(pagamento, assinatura="errada")
        self.assertEqual(resposta.status_code, 401)
        pagamento.refresh_from_db()
        self.assertEqual(pagamento.status, Pagamento.StatusPagamento.PENDENTE)

    def test_token_valido_confirma_e_e_idempotente(self):
        pedido, item, pagamento = self.criar_pedido()
        resposta = self.post_webhook(pagamento)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["status"], "confirmado")
        pedido.refresh_from_db(); item.refresh_from_db(); pagamento.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.StatusPedido.PAGO_PARCIAL)
        self.assertEqual(item.status, ItemAgendamento.StatusItem.CONFIRMADO)
        self.assertEqual(pagamento.status, Pagamento.StatusPagamento.PAGO)

        resposta2 = self.post_webhook(pagamento)
        self.assertEqual(resposta2.json()["status"], "ja_processado")

    def test_evento_nao_confirmacao_e_ignorado(self):
        pedido, item, pagamento = self.criar_pedido()
        resposta = self.post_webhook(pagamento, evento="PAYMENT_CREATED")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["status"], "ignorado")
        pagamento.refresh_from_db()
        self.assertEqual(pagamento.status, Pagamento.StatusPagamento.PENDENTE)

    def test_reconciliacao_confirma_pendente(self):
        pedido, item, pagamento = self.criar_pedido()
        with patch(
            "core.management.commands.reconciliar_pagamentos_asaas"
            ".consultar_cobranca_asaas",
            return_value={
                "id": pagamento.gateway_id,
                "status": "RECEIVED",
                "value": float(pagamento.valor),
            },
        ):
            call_command("reconciliar_pagamentos_asaas", verbosity=0)
        pagamento.refresh_from_db(); pedido.refresh_from_db()
        self.assertEqual(pagamento.status, Pagamento.StatusPagamento.PAGO)
        self.assertEqual(pedido.status, Pedido.StatusPedido.PAGO_PARCIAL)

    def test_valor_divergente_vai_para_tratamento_manual(self):
        pedido, item, pagamento = self.criar_pedido()
        resposta = self.post_webhook(pagamento, valor_centavos=100)
        self.assertEqual(resposta.json()["status"], "tratamento_manual")
        pedido.refresh_from_db(); item.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.StatusPedido.PAGAMENTO_TARDIO)
        self.assertNotEqual(item.status, ItemAgendamento.StatusItem.CONFIRMADO)

    def test_pagamento_apos_expiracao_nao_derruba_revenda(self):
        # Outro cliente confirmou o mesmo horário depois da expiração.
        pedido_tardio, item_tardio, pagamento = self.criar_pedido(expirado=True)
        expirar_pedidos_vencidos()  # libera e cancela o item vencido
        pedido_valido, item_valido, _ = self.criar_pedido(
            cliente=self.outro,
            status_item=ItemAgendamento.StatusItem.CONFIRMADO,
        )
        pedido_valido.status = Pedido.StatusPedido.PAGO_PARCIAL
        pedido_valido.save(update_fields=["status"])

        resposta = self.post_webhook(pagamento)
        self.assertEqual(resposta.json()["status"], "tratamento_manual")
        pagamento.refresh_from_db(); pedido_tardio.refresh_from_db()
        item_tardio.refresh_from_db(); item_valido.refresh_from_db()
        self.assertEqual(
            pagamento.status, Pagamento.StatusPagamento.TRATAMENTO_MANUAL
        )
        self.assertEqual(
            pedido_tardio.status, Pedido.StatusPedido.PAGAMENTO_TARDIO
        )
        self.assertEqual(item_tardio.status, ItemAgendamento.StatusItem.CANCELADO)
        self.assertEqual(item_valido.status, ItemAgendamento.StatusItem.CONFIRMADO)


class AgendaTest(BaseAgendamentoTest):
    def test_constraint_banco_dois_ativos_mesmo_inicio(self):
        self.criar_pedido()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.criar_pedido(cliente=self.outro)

    def test_segundo_cliente_mesmo_horario_nao_reserva(self):
        self.criar_pedido()
        self.client.force_login(self.outro)
        resposta = self.client.post(
            reverse("adicionar_servico_pedido", args=[self.servico.pk]),
            {
                "data_hora_inicio": self.horario.strftime("%Y-%m-%dT%H:%M"),
                "observacao_cliente": "",
            },
        )
        self.assertEqual(resposta.status_code, 200)  # volta com erro
        self.assertFalse(
            ItemAgendamento.objects.filter(pedido__cliente=self.outro).exists()
        )

    def test_expiracao_libera_horario(self):
        pedido, item, _ = self.criar_pedido(expirado=True)
        disponivel, _ = verificar_horario_disponivel(self.horario, 60)
        self.assertTrue(disponivel)
        total = expirar_pedidos_vencidos()
        self.assertEqual(total, 1)
        pedido.refresh_from_db(); item.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.StatusPedido.EXPIRADO)
        self.assertEqual(item.status, ItemAgendamento.StatusItem.CANCELADO)


class ExposicaoConsentimentoTest(BaseAgendamentoTest):
    def test_terapia_quente_fora_da_api_e_do_catalogo(self):
        resposta = self.client.get(reverse("api_lista_servicos"))
        nomes = [s["nome"] for s in resposta.json()]
        self.assertIn("Massagem Relaxante", nomes)
        self.assertNotIn("Tratamento Tântrica", nomes)

        resposta = self.client.get(reverse("listar_servicos"))
        self.assertContains(resposta, "Massagem Relaxante")
        self.assertNotContains(resposta, "Tratamento Tântrica")

        # Ligar o interruptor expõe.
        self.servico_quente.exibir_publicamente = True
        self.servico_quente.save()
        resposta = self.client.get(reverse("api_lista_servicos"))
        self.assertIn(
            "Tratamento Tântrica", [s["nome"] for s in resposta.json()]
        )

    def test_cadastro_exige_consentimento_e_registra(self):
        dados = {
            "nome_completo": "Nova Cliente",
            "email": "nova@teste.com",
            "telefone": "86988887777",
            "cpf": "11144477735",
            "password1": "SenhaForte!2026",
            "password2": "SenhaForte!2026",
        }
        form = CadastroClienteForm(data=dados)
        self.assertFalse(form.is_valid())
        self.assertIn("consentimento_dados", form.errors)

        form = CadastroClienteForm(
            data={**dados, "consentimento_dados": True, "aceite_termos": True}
        )
        self.assertTrue(form.is_valid(), form.errors)
        usuario = form.save()
        self.assertIsNotNone(usuario.consentimento_dados_em)
        self.assertTrue(usuario.consentimento_dados_versao)

    def test_cpf_digito_verificador(self):
        form = CadastroClienteForm(data={
            "nome_completo": "X", "email": "x@teste.com",
            "telefone": "86988887777", "cpf": "52998224726",
            "password1": "SenhaForte!2026", "password2": "SenhaForte!2026",
            "consentimento_dados": True,
            "aceite_termos": True,
        })
        self.assertFalse(form.is_valid())
        self.assertIn("cpf", form.errors)

    def test_anamnese_exige_consentimento_e_registra(self):
        ficha = FichaAnamnese.objects.create(usuario=self.cliente)
        form = FichaAnamneseForm(data={"gestante": True}, instance=ficha)
        self.assertFalse(form.is_valid())
        self.assertIn("consentimento_saude", form.errors)

        form = FichaAnamneseForm(
            data={"gestante": True, "consentimento_saude": True},
            instance=ficha,
        )
        self.assertTrue(form.is_valid(), form.errors)
        ficha = form.save()
        self.assertIsNotNone(ficha.consentimento_em)


class PaginasTest(BaseAgendamentoTest):
    def test_paginas_publicas_e_autenticacao(self):
        for nome in ("home", "listar_servicos", "login", "cadastro_cliente"):
            resposta = self.client.get(reverse(nome))
            self.assertEqual(resposta.status_code, 200, nome)

    def test_paginas_do_cliente_logado(self):
        pedido, item, pagamento = self.criar_pedido()
        self.client.force_login(self.cliente)
        urls = [
            reverse("adicionar_servico_pedido", args=[self.servico.pk]),
            reverse("servicos_selecionados"),
            reverse("realizar_pagamento"),
            reverse("confirmacao_pedido", args=[pedido.codigo_unico]),
            reverse("historico_agendamentos"),
            reverse("detalhar_agendamento", args=[item.pk]),
            reverse("imprimir_agendamento", args=[item.pk]),
            reverse("meu_perfil"),
            reverse("editar_perfil"),
            reverse("minha_anamnese"),
            reverse("editar_anamnese"),
            reverse("trocar_senha"),
        ]
        for url in urls:
            resposta = self.client.get(url)
            self.assertEqual(resposta.status_code, 200, url)

    def test_tela_pix_mostra_valores_com_taxa(self):
        self.criar_pedido()
        self.client.force_login(self.cliente)
        resposta = self.client.get(reverse("realizar_pagamento"))
        self.assertContains(resposta, "61,99")
        self.assertContains(resposta, "Taxa do Pix")
        self.assertContains(resposta, "000201pix-teste")

    def test_status_pagamento_anonimo_401(self):
        pedido, _, _ = self.criar_pedido()
        resposta = self.client.get(
            reverse("status_pagamento_pedido", args=[pedido.codigo_unico])
        )
        self.assertEqual(resposta.status_code, 401)

    def test_seeds_grade_e_exposicao_preservada(self):
        call_command("seed_tudo", verbosity=0)
        self.assertTrue(
            DisponibilidadePadrao.objects.filter(
                dia_semana=6, hora_inicio=time(9, 0), hora_fim=time(14, 0)
            ).exists()
        )
        quente = Servico.objects.get(nome="Tratamento Tântrica")
        self.assertFalse(quente.exibir_publicamente)
        quente.exibir_publicamente = True
        quente.save()
        call_command("seed_servicos", verbosity=0)
        quente.refresh_from_db()
        self.assertTrue(quente.exibir_publicamente)


class DocumentosLegaisTest(BaseAgendamentoTest):
    def test_paginas_legais_publicas_com_versao_e_links(self):
        resposta = self.client.get(reverse("politica_privacidade"))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Política de Privacidade")
        self.assertContains(resposta, f"Versão {VERSAO_POLITICA_PRIVACIDADE}")
        self.assertContains(resposta, "index, follow")
        self.assertContains(resposta, reverse("termos_uso"))

        resposta = self.client.get(reverse("termos_uso"))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Termos de Uso")
        self.assertContains(resposta, f"Versão {VERSAO_TERMOS_USO}")
        # Prazos vêm da configuração real (15 min / 8h no setUp).
        self.assertContains(resposta, "15 minutos")
        self.assertContains(resposta, "8 horas antes")
        self.assertContains(resposta, "R$ 61,99")
        self.assertContains(resposta, reverse("politica_privacidade"))

    def test_links_nos_consentimentos_e_rodape(self):
        resposta = self.client.get(reverse("cadastro_cliente"))
        self.assertContains(resposta, f'href="{reverse("politica_privacidade")}"')
        self.assertContains(resposta, f'href="{reverse("termos_uso")}"')

        self.client.force_login(self.cliente)
        resposta = self.client.get(reverse("editar_anamnese"))
        self.assertContains(resposta, f'href="{reverse("politica_privacidade")}"')

        resposta = self.client.get(reverse("listar_servicos"))
        self.assertContains(resposta, reverse("politica_privacidade"))
        self.assertContains(resposta, reverse("termos_uso"))

    def test_cadastro_sem_aceite_termos_recusado_e_com_registra_versoes(self):
        dados = {
            "nome_completo": "Outra Cliente",
            "email": "outra@teste.com",
            "telefone": "86988887777",
            "cpf": "11144477735",
            "password1": "SenhaForte!2026",
            "password2": "SenhaForte!2026",
            "consentimento_dados": True,
        }
        form = CadastroClienteForm(data=dados)
        self.assertFalse(form.is_valid())
        self.assertIn("aceite_termos", form.errors)

        form = CadastroClienteForm(data={**dados, "aceite_termos": True})
        self.assertTrue(form.is_valid(), form.errors)
        usuario = form.save()
        self.assertIsNotNone(usuario.aceite_termos_em)
        self.assertEqual(usuario.aceite_termos_versao, VERSAO_ACEITE_TERMOS)
        self.assertEqual(
            usuario.consentimento_dados_versao, VERSAO_CONSENTIMENTO_DADOS
        )

    def test_anamnese_registra_versao_da_privacidade(self):
        ficha = FichaAnamnese.objects.create(usuario=self.cliente)
        form = FichaAnamneseForm(
            data={"gestante": True, "consentimento_saude": True},
            instance=ficha,
        )
        self.assertTrue(form.is_valid(), form.errors)
        ficha = form.save()
        self.assertEqual(ficha.consentimento_versao, VERSAO_CONSENTIMENTO_SAUDE)

    def test_aceite_no_pedido_exige_checkbox_e_registra_versao(self):
        pedido, item, pagamento = self.criar_pedido()
        pedido.aceitou_termos = False
        pedido.save(update_fields=["aceitou_termos"])
        self.client.force_login(self.cliente)

        resposta = self.client.post(reverse("realizar_pagamento"), {})
        self.assertEqual(resposta.status_code, 302)
        pedido.refresh_from_db()
        self.assertFalse(pedido.aceitou_termos)
        self.assertIsNone(pedido.aceitou_termos_em)

        with patch(
            "core.views.cliente.criar_cobranca_pix_asaas",
            return_value=pagamento,
        ):
            # Cobrança pendente já existe; o aceite é o que está em teste.
            resposta = self.client.post(
                reverse("realizar_pagamento"), {"aceitou_termos": "on"}
            )
        self.assertEqual(resposta.status_code, 200)
        pedido.refresh_from_db()
        self.assertTrue(pedido.aceitou_termos)
        self.assertIsNotNone(pedido.aceitou_termos_em)
        self.assertEqual(pedido.aceitou_termos_versao, VERSAO_ACEITE_TERMOS)


class PerfilProfissionalFotoTest(BaseAgendamentoTest):
    """Foto do profissional na API pública /api/profissional/."""

    def test_sem_foto_retorna_foto_url_null(self):
        resposta = self.client.get(reverse("api_perfil_profissional"))

        self.assertEqual(resposta.status_code, 200)
        dados = resposta.json()
        self.assertIn("foto_url", dados)
        self.assertIsNone(dados["foto_url"])
        # Compatibilidade: campos anteriores continuam na resposta.
        self.assertEqual(dados["nome_profissional"], "Marcone Montini")
        self.assertIn("whatsapp_link", dados)

    def test_com_foto_retorna_url_absoluta(self):
        import tempfile
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (10, 10), color=(38, 36, 37)).save(buffer, "PNG")
        arquivo = SimpleUploadedFile(
            "marcone.png", buffer.getvalue(), content_type="image/png"
        )

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                config = ConfiguracaoSistema.obter()
                config.foto = arquivo
                config.save()

                resposta = self.client.get(reverse("api_perfil_profissional"))

                self.assertEqual(resposta.status_code, 200)
                foto_url = resposta.json()["foto_url"]
                self.assertTrue(
                    foto_url.startswith(
                        "http://testserver/media/profissional/marcone"
                    ),
                    foto_url,
                )
                self.assertTrue(foto_url.endswith(".png"), foto_url)
