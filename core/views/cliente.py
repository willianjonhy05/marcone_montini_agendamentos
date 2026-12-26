from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from ..forms import (
    AdicionarServicoForm,
    EditarPerfilClienteForm,
    FichaAnamneseForm,
    SolicitarReagendamentoForm,
)
from ..models import (
    CategoriaServico,
    ConfiguracaoSistema,
    FichaAnamnese,
    ItemAgendamento,
    Pagamento,
    Pedido,
    Servico,
    SolicitacaoReagendamento,
)
from ..services.agenda import (
    expirar_pedidos_vencidos,
    listar_horarios_livres,
    trava_agenda,
    verificar_horario_disponivel,
)
from ..services.pagbank import PagBankError, criar_cobranca_pix_pagbank
from ..documentos_legais import VERSAO_ACEITE_TERMOS
from ..services.pix import calcular_valores_pix

from datetime import timedelta, datetime

def _obter_pedido_em_aberto(usuario):
    """
    Retorna o pedido AGUARDANDO_PAGAMENTO ativo do usuário.
    Se existir um pedido vencido, marca como EXPIRADO automaticamente.
    """
    pedido = (
        Pedido.objects.filter(
            cliente=usuario,
            status=Pedido.StatusPedido.AGUARDANDO_PAGAMENTO,
        )
        .order_by("-criado_em")
        .first()
    )
    if pedido and pedido.esta_expirado:
        pedido.status = Pedido.StatusPedido.EXPIRADO
        pedido.save(update_fields=["status"])
        pedido.itens.filter(
            status=ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO
        ).update(status=ItemAgendamento.StatusItem.CANCELADO)
        pedido.pagamentos.filter(
            status=Pagamento.StatusPagamento.PENDENTE
        ).update(status=Pagamento.StatusPagamento.EXPIRADO)
        return None
    return pedido


def _expirar_cobrancas_pendentes(pedido):
    """Valor mudou (item entrou/saiu): cobrança antiga não vale mais."""
    pedido.pagamentos.filter(
        status=Pagamento.StatusPagamento.PENDENTE
    ).update(status=Pagamento.StatusPagamento.EXPIRADO)


# ---------------------------------------------------------------------------
# 1. Catálogo de serviços (público)
# ---------------------------------------------------------------------------
def listar_servicos(request):
    """Lista todas as categorias e serviços ativos."""
    # Só serviços expostos publicamente (terapias quentes ficam fora até
    # o interruptor exibir_publicamente ser ligado no admin).
    servicos = Servico.objects.filter(
        ativo=True, categoria__ativo=True, exibir_publicamente=True
    ).select_related("categoria")
    categoria_slug = request.GET.get("categoria")
    if categoria_slug:
        servicos = servicos.filter(categoria__slug=categoria_slug)

    categorias = CategoriaServico.objects.filter(
        ativo=True, servicos__in=servicos
    ).distinct().order_by("ordem_exibicao", "nome")
    agrupados = [
        (
            categoria,
            [s for s in servicos if s.categoria_id == categoria.pk],
        )
        for categoria in categorias
    ]

    return render(
        request,
        "cliente/servicos.html",
        {
            "categorias": categorias,
            "agrupados": agrupados,
            "servicos": servicos,
            "categoria_ativa": categoria_slug,
            "config": ConfiguracaoSistema.obter(),
        },
    )


# ---------------------------------------------------------------------------
# 2. Seleção de serviços (carrinho)
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET", "POST"])
def adicionar_servico_pedido(request, servico_id):
    """Permite escolher data/hora e observação e incluir no pedido atual."""
    servico = get_object_or_404(
        Servico, pk=servico_id, ativo=True, exibir_publicamente=True
    )

    if request.method == "POST":
        form = AdicionarServicoForm(request.POST)
        if form.is_valid():
            data_hora_inicio = form.cleaned_data["data_hora_inicio"]
            # Trava + reverificação dentro da transação: dois clientes no
            # mesmo slot não passam os dois (double-booking).
            with trava_agenda():
                expirar_pedidos_vencidos()
                disponivel, erro = verificar_horario_disponivel(
                    data_hora_inicio=data_hora_inicio,
                    duracao_minutos=servico.duracao_minutos,
                )
                if disponivel:
                    pedido = _obter_pedido_em_aberto(request.user)
                    if not pedido:
                        pedido = Pedido.objects.create(cliente=request.user)
                    item = form.save(commit=False)
                    item.pedido = pedido
                    item.servico = servico
                    item.preco_no_momento = servico.preco
                    item.save()
                    pedido.recalcular_valores()
                    _expirar_cobrancas_pendentes(pedido)
            if not disponivel:
                messages.error(request, erro)
            else:
                messages.success(
                    request,
                    f"'{servico.nome}' adicionado ao seu agendamento!",
                )
                return redirect("servicos_selecionados")
    else:
        form = AdicionarServicoForm()

    return render(
        request,
        "cliente/adicionar_servico.html",
        {"servico": servico, "form": form},
    )


@login_required
def servicos_selecionados(request):
    """Exibe os serviços selecionados antes de ir para o pagamento Pix."""
    pedido = _obter_pedido_em_aberto(request.user)
    itens = (
        pedido.itens.select_related("servico", "servico__categoria")
        if pedido
        else []
    )
    ficha = FichaAnamnese.objects.filter(usuario=request.user).first()
    anamnese_preenchida = bool(
        ficha
        and (
            ficha.gestante
            or ficha.hipertenso
            or ficha.possui_lesao_ou_protese
            or ficha.alergia_oleos_ou_cremes
            or ficha.problemas_circulatorios
            or ficha.observacoes_gerais
        )
    )

    valores = (
        calcular_valores_pix(pedido.valor_total, pedido.valor_sinal)
        if pedido
        else None
    )
    return render(
        request,
        "cliente/servicos_selecionados.html",
        {
            "pedido": pedido,
            "itens": itens,
            "valores": valores,
            "config": ConfiguracaoSistema.obter(),
            "anamnese_preenchida": anamnese_preenchida,
        },
    )

@login_required
@require_POST
def remover_item_pedido(request, item_id):
    """Remove um serviço do pedido ainda não pago."""
    item = get_object_or_404(
        ItemAgendamento,
        pk=item_id,
        pedido__cliente=request.user,
        pedido__status=Pedido.StatusPedido.AGUARDANDO_PAGAMENTO,
    )
    pedido = item.pedido
    item.delete()
    if pedido.itens.exists():
        pedido.recalcular_valores()
        _expirar_cobrancas_pendentes(pedido)
    else:
        pedido.delete()
    messages.info(request, "Serviço removido da sua seleção.")
    return redirect("servicos_selecionados")


# ---------------------------------------------------------------------------
# 3. Pagamento (Pix 50% via PagBank)
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET", "POST"])
def realizar_pagamento(request):
    """Gera (ou exibe) o QR Code Pix de 50% para o pedido em aberto."""
    pedido = _obter_pedido_em_aberto(request.user)
    if not pedido or not pedido.itens.exists():
        messages.warning(
            request,
            "Você não possui serviços selecionados ou seu tempo de pagamento expirou.",
        )
        return redirect("listar_servicos")

    if request.method == "POST" and not pedido.aceitou_termos:
        aceite = request.POST.get("aceitou_termos") == "on"
        if not aceite:
            messages.error(
                request,
                "É necessário aceitar a política de cancelamento e reagendamento.",
            )
            return redirect("servicos_selecionados")
        pedido.aceitou_termos = True
        pedido.aceitou_termos_em = timezone.now()
        pedido.aceitou_termos_versao = VERSAO_ACEITE_TERMOS
        pedido.save(
            update_fields=[
                "aceitou_termos",
                "aceitou_termos_em",
                "aceitou_termos_versao",
            ]
        )

    valores = calcular_valores_pix(pedido.valor_total, pedido.valor_sinal)
    pagamento = (
        pedido.pagamentos.filter(
            tipo=Pagamento.TipoPagamento.SINAL_PIX,
            status=Pagamento.StatusPagamento.PENDENTE,
        )
        .order_by("-criado_em")
        .first()
    )
    # Cobrança antiga com valor diferente do atual não é reaproveitada.
    if pagamento and pagamento.valor != valores.valor_cobranca:
        pagamento.status = Pagamento.StatusPagamento.EXPIRADO
        pagamento.save(update_fields=["status"])
        pagamento = None

    if not pagamento:
        try:
            pagamento = criar_cobranca_pix_pagbank(pedido)
        except PagBankError as exc:
            messages.error(
                request,
                f"Não foi possível gerar o Pix no momento: {exc}",
            )
            return redirect("servicos_selecionados")

    return render(
        request,
        "cliente/realizar_pagamento.html",
        {
            "pedido": pedido,
            "pagamento": pagamento,
            "valores": valores,
            "itens": pedido.itens.select_related("servico"),
            "config": ConfiguracaoSistema.obter(),
        },
    )


@login_required
def confirmacao_pedido(request, codigo_unico):
    """Tela de confirmação após o Pix (ou aviso de tratamento manual)."""
    pedido = get_object_or_404(
        Pedido.objects.prefetch_related("itens__servico"),
        codigo_unico=codigo_unico,
        cliente=request.user,
    )
    valores = calcular_valores_pix(pedido.valor_total, pedido.valor_sinal)
    return render(
        request,
        "cliente/confirmacao_pedido.html",
        {
            "pedido": pedido,
            "itens": pedido.itens.all(),
            "valores": valores,
            "config": ConfiguracaoSistema.obter(),
        },
    )


# ---------------------------------------------------------------------------
# 4. Histórico, Detalhes, Impressão/PDF e Reagendamento
# ---------------------------------------------------------------------------
@login_required
def historico_agendamentos(request):
    """Lista todos os agendamentos do cliente (confirmados, concluídos, etc.)."""
    itens = (
        ItemAgendamento.objects.filter(pedido__cliente=request.user)
        .select_related("pedido", "servico", "servico__categoria")
        .order_by("-data_hora_inicio")
    )
    return render(
        request,
        "cliente/historico_agendamentos.html",
        {"itens": itens},
    )


@login_required
def detalhar_agendamento(request, item_id):
    """Detalhes do agendamento com opção de imprimir/PDF e reagendar."""
    item = get_object_or_404(
        ItemAgendamento.objects.select_related(
            "pedido", "servico", "servico__categoria"
        ),
        pk=item_id,
        pedido__cliente=request.user,
    )
    config = ConfiguracaoSistema.obter()
    solicitacoes = item.solicitacoes_reagendamento.order_by("-criado_em")

    return render(
        request,
        "cliente/detalhar_agendamento.html",
        {
            "item": item,
            "config": config,
            "solicitacoes": solicitacoes,
            "pode_reagendar": item.pode_solicitar_reagendamento,
        },
    )


@login_required
def imprimir_agendamento(request, item_id):
    """
    Página limpa para impressão e salvamento em PDF via navegador
    (@media print).
    """
    item = get_object_or_404(
        ItemAgendamento.objects.select_related(
            "pedido", "servico", "servico__categoria"
        ),
        pk=item_id,
        pedido__cliente=request.user,
    )
    return render(
        request,
        "cliente/imprimir_agendamento.html",
        {
            "item": item,
            "config": ConfiguracaoSistema.obter(),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def solicitar_reagendamento(request, item_id):
    """Solicita troca de data/hora sujeita à aprovação do Marcone."""
    item = get_object_or_404(
        ItemAgendamento.objects.select_related("servico", "pedido"),
        pk=item_id,
        pedido__cliente=request.user,
    )
    config = ConfiguracaoSistema.obter()

    if not item.pode_solicitar_reagendamento:
        messages.warning(
            request,
            f"O reagendamento pelo sistema só é permitido até "
            f"{config.antecedencia_minima_reagendamento_horas} horas antes "
            "do serviço. Entre em contato pelo WhatsApp.",
        )
        return redirect("detalhar_agendamento", item_id=item.pk)

    if request.method == "POST":
        form = SolicitarReagendamentoForm(request.POST)
        if form.is_valid():
            nova_data = form.cleaned_data["nova_data_hora_inicio"]
            with trava_agenda():
                expirar_pedidos_vencidos()
                disponivel, erro = verificar_horario_disponivel(
                    data_hora_inicio=nova_data,
                    duracao_minutos=item.servico.duracao_minutos,
                    ignorar_item_id=item.pk,
                )
                if disponivel:
                    solicitacao = form.save(commit=False)
                    solicitacao.item_agendamento = item
                    solicitacao.solicitado_por = (
                        SolicitacaoReagendamento.OrigemSolicitacao.CLIENTE
                    )
                    solicitacao.save()
                    item.status = ItemAgendamento.StatusItem.EM_REAGENDAMENTO
                    item.save(update_fields=["status"])
            if not disponivel:
                messages.error(request, erro)
            else:

                messages.success(
                    request,
                    "Solicitação enviada! Aguarde a aprovação do profissional.",
                )
                return redirect("detalhar_agendamento", item_id=item.pk)
    else:
        form = SolicitarReagendamentoForm()

    return render(
        request,
        "cliente/solicitar_reagendamento.html",
        {"item": item, "form": form},
    )


# ---------------------------------------------------------------------------
# 5. Perfil do cliente
# ---------------------------------------------------------------------------
@login_required
def meu_perfil(request):
    """Exibe os dados cadastrais do cliente."""
    return render(
        request,
        "cliente/meu_perfil.html",
        {"usuario": request.user},
    )


@login_required
@require_http_methods(["GET", "POST"])
def editar_perfil(request):
    """Permite ao cliente atualizar nome, telefone e data de nascimento."""
    if request.method == "POST":
        form = EditarPerfilClienteForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Perfil atualizado com sucesso!")
            return redirect("meu_perfil")
    else:
        form = EditarPerfilClienteForm(instance=request.user)

    return render(
        request,
        "cliente/editar_perfil.html",
        {"form": form},
    )


# ---------------------------------------------------------------------------
# 6. Ficha de Anamnese
# ---------------------------------------------------------------------------
@login_required
def minha_anamnese(request):
    """Visualiza a ficha de anamnese do cliente."""
    ficha, _ = FichaAnamnese.objects.get_or_create(usuario=request.user)
    return render(
        request,
        "cliente/minha_anamnese.html",
        {"ficha": ficha},
    )


@login_required
@require_http_methods(["GET", "POST"])
def editar_anamnese(request):
    """Preenche ou atualiza a ficha de anamnese."""
    ficha, _ = FichaAnamnese.objects.get_or_create(usuario=request.user)

    if request.method == "POST":
        form = FichaAnamneseForm(request.POST, instance=ficha)
        if form.is_valid():
            form.save()
            messages.success(request, "Ficha de anamnese salva com sucesso!")
            return redirect("minha_anamnese")
    else:
        form = FichaAnamneseForm(instance=ficha)

    return render(
        request,
        "cliente/editar_anamnese.html",
        {"form": form},
    )


@login_required
@require_POST
def reativar_pedido_expirado(request, pedido_id):
    """
    Cria um novo pedido a partir de um pedido expirado, validando se os
    horários ainda estão livres.
    """
    pedido_antigo = get_object_or_404(
        Pedido.objects.prefetch_related("itens__servico"),
        pk=pedido_id,
        cliente=request.user,
        status=Pedido.StatusPedido.EXPIRADO,
    )

    # Verifica se já não existe um pedido em aberto
    pedido_atual = _obter_pedido_em_aberto(request.user)
    if pedido_atual:
        messages.warning(
            request,
            "Finalize ou cancele seu agendamento em aberto antes de reativar outro.",
        )
        return redirect("servicos_selecionados")

    itens_validos = []
    itens_indisponiveis = []

    with trava_agenda():
        expirar_pedidos_vencidos()
        for item in pedido_antigo.itens.all():
            if not item.servico.exibir_publicamente:
                itens_indisponiveis.append(item.servico.nome)
                continue
            disponivel, _ = verificar_horario_disponivel(
                data_hora_inicio=item.data_hora_inicio,
                duracao_minutos=item.servico.duracao_minutos,
            )
            if disponivel:
                itens_validos.append(item)
            else:
                itens_indisponiveis.append(item.servico.nome)

        if itens_validos:
            novo_pedido = Pedido.objects.create(cliente=request.user)
            for item_antigo in itens_validos:
                ItemAgendamento.objects.create(
                    pedido=novo_pedido,
                    servico=item_antigo.servico,
                    data_hora_inicio=item_antigo.data_hora_inicio,
                    preco_no_momento=item_antigo.servico.preco,
                    observacao_cliente=item_antigo.observacao_cliente,
                )
            novo_pedido.recalcular_valores()

    if not itens_validos:
        messages.error(
            request,
            "Infelizmente os horários do pedido anterior já foram ocupados. "
            "Escolha novos horários.",
        )
        return redirect("listar_servicos")

    if itens_indisponiveis:
        nomes = ", ".join(itens_indisponiveis)
        messages.warning(
            request,
            f"Pedido reativado, mas os seguintes serviços não estavam mais "
            f"disponíveis no mesmo horário: {nomes}.",
        )
    else:
        messages.success(
            request,
            "Pedido reativado! Você tem um novo prazo para realizar o Pix.",
        )

    return redirect("servicos_selecionados")



@login_required
@require_POST
def cancelar_pedido_em_aberto(request):
    """Cancela o pedido aguardando pagamento e libera os horários na hora."""
    pedido = _obter_pedido_em_aberto(request.user)
    if not pedido:
        messages.info(request, "Você não possui nenhum pedido em aberto.")
        return redirect("listar_servicos")

    with transaction.atomic():
        pedido.status = Pedido.StatusPedido.CANCELADO
        pedido.save(update_fields=["status"])

        pedido.itens.filter(
            status=ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO
        ).update(status=ItemAgendamento.StatusItem.CANCELADO)

        pedido.pagamentos.filter(
            status=Pagamento.StatusPagamento.PENDENTE
        ).update(status=Pagamento.StatusPagamento.EXPIRADO)

    messages.info(
        request,
        "Seu agendamento em aberto foi cancelado e os horários foram liberados.",
    )
    return redirect("listar_servicos")


@require_GET
def horarios_livres_servico(request, servico_id):
    """
    Endpoint AJAX: GET /servicos/<id>/horarios-livres/?data=2026-12-28
    Retorna {"horarios": ["08:00", "08:30", ...]}.
    """
    servico = get_object_or_404(
        Servico, pk=servico_id, ativo=True, exibir_publicamente=True
    )
    data_str = request.GET.get("data", "").strip()

    try:
        data_ref = datetime.strptime(data_str, "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse(
            {"erro": "Data inválida. Use o formato YYYY-MM-DD."},
            status=400,
        )

    horarios = listar_horarios_livres(
        data_ref=data_ref,
        duracao_minutos=servico.duracao_minutos,
    )
    return JsonResponse(
        {
            "servico_id": servico.pk,
            "data": data_str,
            "duracao_minutos": servico.duracao_minutos,
            "horarios": horarios,
        }
    )    