"""Painel do profissional (Marcone, superusuário).

Toda view aqui exige login + is_superuser. Cliente logado recebe 403;
anônimo é mandado para o login. Regras de agenda/pagamento são as que
já existem em core.services — este módulo só orquestra telas e ações.
"""

import csv
import re
from datetime import date, datetime, timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..forms.profissional import (
    BloqueioAgendaForm,
    CancelarAgendamentoForm,
    CategoriaServicoForm,
    ConfiguracaoSistemaForm,
    DisponibilidadePadraoForm,
    ReagendarForm,
    RecusarReagendamentoForm,
    ResolverTratamentoManualForm,
    ServicoForm,
)
from ..models import (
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
from ..services.agenda import (
    expirar_pedidos_vencidos,
    trava_agenda,
    verificar_horario_disponivel,
)

STATUS_ATIVOS = [
    ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO,
    ItemAgendamento.StatusItem.CONFIRMADO,
    ItemAgendamento.StatusItem.EM_REAGENDAMENTO,
]


def superusuario_required(view):
    @wraps(view)
    @login_required
    def _protegida(request, *args, **kwargs):
        if not request.user.is_superuser:
            return HttpResponseForbidden(
                "Área restrita ao profissional responsável."
            )
        return view(request, *args, **kwargs)

    return _protegida


def _auditar(request, acao, descricao=""):
    RegistroAcaoPainel.objects.create(
        usuario=request.user, acao=acao, descricao=descricao
    )


def _paginar(request, itens, por_pagina=10):
    paginator = Paginator(itens, por_pagina)
    return paginator.get_page(request.GET.get("pagina"))


def _busca(request):
    return (request.GET.get("q") or "").strip()


def _link_whatsapp(telefone):
    digitos = re.sub(r"\D", "", telefone or "")
    if not digitos:
        return ""
    if not digitos.startswith("55"):
        digitos = f"55{digitos}"
    return f"https://wa.me/{digitos}"


def _preparar_itens(itens):
    """Anexa sinal pago/pendente e link de WhatsApp a cada item."""
    for item in itens:
        sinal = next(
            (
                p
                for p in item.pedido.pagamentos.all()
                if p.tipo == Pagamento.TipoPagamento.SINAL_PIX
                and p.status == Pagamento.StatusPagamento.PAGO
            ),
            None,
        )
        item.sinal_pago = sinal is not None
        item.whatsapp_link = _link_whatsapp(item.pedido.cliente.telefone)
    return itens


def _itens_do_dia(dia):
    inicio = timezone.make_aware(datetime.combine(dia, datetime.min.time()))
    fim = inicio + timedelta(days=1)
    itens = (
        ItemAgendamento.objects.filter(
            data_hora_inicio__gte=inicio, data_hora_inicio__lt=fim
        )
        .select_related("servico", "pedido__cliente")
        .prefetch_related("pedido__pagamentos")
        .order_by("data_hora_inicio")
    )
    return _preparar_itens(list(itens))


def _data_param(request, padrao=None):
    bruto = request.GET.get("data") or request.POST.get("data")
    try:
        return date.fromisoformat(bruto) if bruto else (padrao or timezone.localdate())
    except ValueError:
        return padrao or timezone.localdate()


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@superusuario_required
def dashboard(request):
    expirar_pedidos_vencidos()
    hoje = timezone.localdate()
    inicio_hoje = timezone.make_aware(datetime.combine(hoje, datetime.min.time()))
    inicio_semana = inicio_hoje - timedelta(days=hoje.weekday())

    def sinais_desde(inicio):
        total = Pagamento.objects.filter(
            tipo=Pagamento.TipoPagamento.SINAL_PIX,
            status=Pagamento.StatusPagamento.PAGO,
            pago_em__gte=inicio,
        ).aggregate(total=Sum("valor_sinal_liquido"))["total"]
        return total or 0

    itens_hoje = _itens_do_dia(hoje)
    proximos = _preparar_itens(
        list(
            ItemAgendamento.objects.filter(
                data_hora_inicio__gte=timezone.now(),
                status__in=[
                    ItemAgendamento.StatusItem.CONFIRMADO,
                    ItemAgendamento.StatusItem.EM_REAGENDAMENTO,
                ],
            )
            .select_related("servico", "pedido__cliente")
            .prefetch_related("pedido__pagamentos")
            .order_by("data_hora_inicio")[:5]
        )
    )
    contexto = {
        "hoje": hoje,
        "itens_hoje": itens_hoje,
        "proximos": proximos,
        "sinais_hoje": sinais_desde(inicio_hoje),
        "sinais_semana": sinais_desde(inicio_semana),
        "pendentes_manual": Pagamento.objects.filter(
            status=Pagamento.StatusPagamento.TRATAMENTO_MANUAL
        ).count(),
        "pendentes_reagendamento": SolicitacaoReagendamento.objects.filter(
            status=SolicitacaoReagendamento.StatusSolicitacao.PENDENTE
        ).count(),
        "reservas_expirando": Pedido.objects.filter(
            status=Pedido.StatusPedido.AGUARDANDO_PAGAMENTO,
            expira_em__gt=timezone.now(),
        )
        .select_related("cliente")
        .order_by("expira_em")[:5],
    }
    return render(request, "profissional/dashboard.html", contexto)


# ---------------------------------------------------------------------------
# Agenda do dia / semana / CSV
# ---------------------------------------------------------------------------
@superusuario_required
def agenda_dia(request):
    dia = _data_param(request)
    itens = _itens_do_dia(dia)
    contexto = {
        "dia": dia,
        "dia_anterior": dia - timedelta(days=1),
        "dia_seguinte": dia + timedelta(days=1),
        "itens": itens,
        "imprimir": request.GET.get("imprimir") == "1",
    }
    return render(request, "profissional/agenda_dia.html", contexto)


@superusuario_required
def agenda_semana(request):
    dia = _data_param(request)
    segunda = dia - timedelta(days=dia.weekday())
    dias = []
    for deslocamento in range(7):
        data_ref = segunda + timedelta(days=deslocamento)
        dias.append({"data": data_ref, "itens": _itens_do_dia(data_ref)})
    contexto = {
        "segunda": segunda,
        "domingo": segunda + timedelta(days=6),
        "semana_anterior": segunda - timedelta(days=7),
        "semana_seguinte": segunda + timedelta(days=7),
        "dias": dias,
    }
    return render(request, "profissional/agenda_semana.html", contexto)


@superusuario_required
def agenda_dia_csv(request):
    dia = _data_param(request)
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = (
        f'attachment; filename="agenda-{dia.isoformat()}.csv"'
    )
    escritor = csv.writer(resposta)
    escritor.writerow(
        ["Horário", "Cliente", "Telefone", "Serviço", "Status", "Sinal pago"]
    )
    for item in _itens_do_dia(dia):
        escritor.writerow(
            [
                timezone.localtime(item.data_hora_inicio).strftime("%H:%M"),
                item.pedido.cliente.nome_completo,
                item.pedido.cliente.telefone,
                item.servico.nome,
                item.get_status_display(),
                "Sim" if item.sinal_pago else "Não",
            ]
        )
    return resposta


# ---------------------------------------------------------------------------
# Ações sobre agendamento: concluir, falta, reagendar, cancelar
# ---------------------------------------------------------------------------
@superusuario_required
@require_POST
def concluir_atendimento(request, item_id):
    item = get_object_or_404(
        ItemAgendamento.objects.select_related("pedido", "servico"), pk=item_id
    )
    if item.status not in (
        ItemAgendamento.StatusItem.CONFIRMADO,
        ItemAgendamento.StatusItem.EM_REAGENDAMENTO,
    ):
        messages.error(request, "Só dá para concluir atendimento confirmado.")
        return redirect("painel_agenda_dia")
    item.status = ItemAgendamento.StatusItem.CONCLUIDO
    item.save(update_fields=["status"])
    # Baixa do restante presencial (se ainda não registrada).
    pedido = item.pedido
    ja_tem_restante = pedido.pagamentos.filter(
        tipo=Pagamento.TipoPagamento.RESTANTE_PRESENCIAL,
        status=Pagamento.StatusPagamento.PAGO,
    ).exists()
    if not ja_tem_restante and pedido.valor_restante > 0:
        metodo = request.POST.get("metodo_restante") or Pagamento.MetodoPresencial.PIX
        if metodo not in Pagamento.MetodoPresencial.values:
            metodo = Pagamento.MetodoPresencial.PIX
        Pagamento.objects.create(
            pedido=pedido,
            tipo=Pagamento.TipoPagamento.RESTANTE_PRESENCIAL,
            metodo=metodo,
            valor=pedido.valor_restante,
            status=Pagamento.StatusPagamento.PAGO,
            pago_em=timezone.now(),
        )
    if not pedido.itens.filter(status__in=STATUS_ATIVOS).exists():
        pedido.status = Pedido.StatusPedido.CONCLUIDO
        pedido.save(update_fields=["status"])
    _auditar(
        request,
        "concluir_atendimento",
        f"{item.servico.nome} de {pedido.cliente.nome_completo} "
        f"em {timezone.localtime(item.data_hora_inicio):%d/%m/%Y %H:%M}",
    )
    messages.success(request, "Atendimento concluído.")
    return redirect(
        f"{reverse('painel_agenda_dia')}?data="
        f"{timezone.localtime(item.data_hora_inicio).date().isoformat()}"
    )


@superusuario_required
@require_POST
def marcar_falta(request, item_id):
    item = get_object_or_404(
        ItemAgendamento.objects.select_related("pedido", "servico"), pk=item_id
    )
    if item.status not in (
        ItemAgendamento.StatusItem.CONFIRMADO,
        ItemAgendamento.StatusItem.EM_REAGENDAMENTO,
    ):
        messages.error(request, "Só dá para marcar falta em atendimento confirmado.")
        return redirect("painel_agenda_dia")
    item.status = ItemAgendamento.StatusItem.NO_SHOW
    item.save(update_fields=["status"])
    _auditar(
        request,
        "marcar_falta",
        f"{item.servico.nome} de {item.pedido.cliente.nome_completo} "
        f"em {timezone.localtime(item.data_hora_inicio):%d/%m/%Y %H:%M} "
        "(crédito para reagendar)",
    )
    messages.success(
        request, "Falta registrada. O cliente mantém o crédito para reagendar."
    )
    return redirect(
        f"{reverse('painel_agenda_dia')}?data="
        f"{timezone.localtime(item.data_hora_inicio).date().isoformat()}"
    )


def _horarios_livres_ignorando(data_ref, duracao_minutos, ignorar_item_id):
    livres = []
    disponibilidades = DisponibilidadePadrao.objects.filter(
        dia_semana=data_ref.weekday(), ativo=True
    ).order_by("hora_inicio")
    tz = timezone.get_current_timezone()
    for disp in disponibilidades:
        atual = timezone.make_aware(datetime.combine(data_ref, disp.hora_inicio), tz)
        limite = timezone.make_aware(datetime.combine(data_ref, disp.hora_fim), tz)
        while atual + timedelta(minutes=duracao_minutos) <= limite:
            disponivel, _ = verificar_horario_disponivel(
                atual, duracao_minutos, ignorar_item_id=ignorar_item_id
            )
            if disponivel:
                livres.append(atual.strftime("%H:%M"))
            atual += timedelta(minutes=30)
    return livres


@superusuario_required
def reagendar_agendamento(request, item_id):
    item = get_object_or_404(
        ItemAgendamento.objects.select_related("pedido__cliente", "servico"),
        pk=item_id,
    )
    if item.status not in (
        ItemAgendamento.StatusItem.CONFIRMADO,
        ItemAgendamento.StatusItem.EM_REAGENDAMENTO,
        ItemAgendamento.StatusItem.NO_SHOW,
    ):
        messages.error(request, "Este agendamento não pode ser reagendado.")
        return redirect("painel_agenda_dia")
    data_escolhida = _data_param(
        request, padrao=timezone.localtime(item.data_hora_inicio).date()
    )
    if request.method == "POST":
        form = ReagendarForm(request.POST)
        if form.is_valid():
            nova_data = timezone.make_aware(
                datetime.combine(
                    form.cleaned_data["data"], form.cleaned_data["hora"]
                )
            )
            with trava_agenda():
                expirar_pedidos_vencidos()
                disponivel, erro = verificar_horario_disponivel(
                    nova_data,
                    item.servico.duracao_minutos,
                    ignorar_item_id=item.pk,
                )
                if disponivel:
                    SolicitacaoReagendamento.objects.create(
                        item_agendamento=item,
                        solicitado_por=(
                            SolicitacaoReagendamento.OrigemSolicitacao.PROFISSIONAL
                        ),
                        nova_data_hora_inicio=nova_data,
                        motivo=form.cleaned_data["motivo"],
                        status=(
                            SolicitacaoReagendamento.StatusSolicitacao.APROVADO
                        ),
                        resolvido_em=timezone.now(),
                    )
                    item.data_hora_inicio = nova_data
                    item.status = ItemAgendamento.StatusItem.CONFIRMADO
                    item.save(update_fields=["data_hora_inicio", "data_hora_fim", "status"])
            if not disponivel:
                messages.error(request, erro)
            else:
                _auditar(
                    request,
                    "reagendar",
                    f"{item.servico.nome} de {item.pedido.cliente.nome_completo} "
                    f"para {timezone.localtime(nova_data):%d/%m/%Y %H:%M}",
                )
                messages.success(request, "Agendamento reagendado.")
                return redirect(
                    f"{reverse('painel_agenda_dia')}?data={nova_data.date().isoformat()}"
                )
    else:
        form = ReagendarForm(initial={"data": data_escolhida})
    contexto = {
        "item": item,
        "form": form,
        "data_escolhida": data_escolhida,
        "horarios_livres": _horarios_livres_ignorando(
            data_escolhida, item.servico.duracao_minutos, item.pk
        ),
    }
    return render(request, "profissional/reagendar.html", contexto)


@superusuario_required
def cancelar_agendamento(request, item_id):
    item = get_object_or_404(
        ItemAgendamento.objects.select_related("pedido__cliente", "servico"),
        pk=item_id,
    )
    if item.status not in STATUS_ATIVOS:
        messages.error(request, "Este agendamento já não está ativo.")
        return redirect("painel_agenda_dia")
    if request.method == "POST":
        form = CancelarAgendamentoForm(request.POST)
        if form.is_valid():
            motivo = form.cleaned_data["motivo"]
            item.status = ItemAgendamento.StatusItem.CANCELADO
            item.motivo_cancelamento = motivo
            item.cancelado_em = timezone.now()
            item.save(
                update_fields=["status", "motivo_cancelamento", "cancelado_em"]
            )
            # Sinal já pago: destino vai para tratamento manual.
            # Nenhum reembolso automático é inventado aqui.
            sinais = item.pedido.pagamentos.filter(
                tipo=Pagamento.TipoPagamento.SINAL_PIX,
                status=Pagamento.StatusPagamento.PAGO,
            )
            for sinal in sinais:
                sinal.status = Pagamento.StatusPagamento.TRATAMENTO_MANUAL
                sinal.resolucao_manual = (
                    f"Agendamento cancelado pelo painel. Motivo: {motivo}. "
                    "Definir destino do sinal (reembolso ou crédito)."
                )
                sinal.save(update_fields=["status", "resolucao_manual"])
            if not item.pedido.itens.filter(status__in=STATUS_ATIVOS).exists():
                item.pedido.status = Pedido.StatusPedido.CANCELADO
                item.pedido.save(update_fields=["status"])
            _auditar(
                request,
                "cancelar_agendamento",
                f"{item.servico.nome} de {item.pedido.cliente.nome_completo} "
                f"em {timezone.localtime(item.data_hora_inicio):%d/%m/%Y %H:%M}. "
                f"Motivo: {motivo}",
            )
            messages.success(
                request,
                "Agendamento cancelado. Se havia sinal pago, ele foi para a "
                "fila de tratamento manual para você definir o destino.",
            )
            return redirect("painel_agenda_dia")
    else:
        form = CancelarAgendamentoForm()
    return render(
        request, "profissional/cancelar.html", {"item": item, "form": form}
    )


# ---------------------------------------------------------------------------
# Pedidos de reagendamento dos clientes
# ---------------------------------------------------------------------------
@superusuario_required
def solicitacoes_reagendamento(request):
    solicitacoes = (
        SolicitacaoReagendamento.objects.filter(
            status=SolicitacaoReagendamento.StatusSolicitacao.PENDENTE
        )
        .select_related(
            "item_agendamento__servico", "item_agendamento__pedido__cliente"
        )
        .order_by("criado_em")
    )
    return render(
        request,
        "profissional/solicitacoes.html",
        {"pagina": _paginar(request, solicitacoes)},
    )


@superusuario_required
@require_POST
def aprovar_reagendamento(request, solicitacao_id):
    solicitacao = get_object_or_404(
        SolicitacaoReagendamento.objects.select_related(
            "item_agendamento__servico", "item_agendamento__pedido__cliente"
        ),
        pk=solicitacao_id,
        status=SolicitacaoReagendamento.StatusSolicitacao.PENDENTE,
    )
    item = solicitacao.item_agendamento
    with trava_agenda():
        expirar_pedidos_vencidos()
        disponivel, erro = verificar_horario_disponivel(
            solicitacao.nova_data_hora_inicio,
            item.servico.duracao_minutos,
            ignorar_item_id=item.pk,
        )
        if disponivel:
            item.data_hora_inicio = solicitacao.nova_data_hora_inicio
            item.status = ItemAgendamento.StatusItem.CONFIRMADO
            item.save(update_fields=["data_hora_inicio", "data_hora_fim", "status"])
            solicitacao.status = (
                SolicitacaoReagendamento.StatusSolicitacao.APROVADO
            )
            solicitacao.resolvido_em = timezone.now()
            solicitacao.save(update_fields=["status", "resolvido_em"])
    if not disponivel:
        messages.error(
            request,
            f"Não deu para aprovar: {erro} O pedido continua pendente.",
        )
    else:
        _auditar(
            request,
            "aprovar_reagendamento",
            f"{item.servico.nome} de {item.pedido.cliente.nome_completo} "
            f"para {timezone.localtime(item.data_hora_inicio):%d/%m/%Y %H:%M}",
        )
        messages.success(request, "Reagendamento aprovado.")
    return redirect("painel_solicitacoes")


@superusuario_required
def recusar_reagendamento(request, solicitacao_id):
    solicitacao = get_object_or_404(
        SolicitacaoReagendamento.objects.select_related(
            "item_agendamento__servico", "item_agendamento__pedido__cliente"
        ),
        pk=solicitacao_id,
        status=SolicitacaoReagendamento.StatusSolicitacao.PENDENTE,
    )
    if request.method == "POST":
        form = RecusarReagendamentoForm(request.POST)
        if form.is_valid():
            solicitacao.status = (
                SolicitacaoReagendamento.StatusSolicitacao.RECUSADO
            )
            solicitacao.resposta_profissional = form.cleaned_data["resposta"]
            solicitacao.resolvido_em = timezone.now()
            solicitacao.save(
                update_fields=["status", "resposta_profissional", "resolvido_em"]
            )
            item = solicitacao.item_agendamento
            if item.status == ItemAgendamento.StatusItem.EM_REAGENDAMENTO:
                item.status = ItemAgendamento.StatusItem.CONFIRMADO
                item.save(update_fields=["status"])
            _auditar(
                request,
                "recusar_reagendamento",
                f"{item.servico.nome} de {item.pedido.cliente.nome_completo}",
            )
            messages.success(request, "Pedido de reagendamento recusado.")
            return redirect("painel_solicitacoes")
    else:
        form = RecusarReagendamentoForm()
    return render(
        request,
        "profissional/recusar_reagendamento.html",
        {"solicitacao": solicitacao, "form": form},
    )


# ---------------------------------------------------------------------------
# Tratamento manual de pagamentos
# ---------------------------------------------------------------------------
@superusuario_required
def tratamento_manual(request):
    pagamentos = (
        Pagamento.objects.filter(
            status=Pagamento.StatusPagamento.TRATAMENTO_MANUAL
        )
        .select_related("pedido__cliente")
        .order_by("criado_em")
    )
    return render(
        request,
        "profissional/tratamento_manual.html",
        {"pagina": _paginar(request, pagamentos)},
    )


@superusuario_required
def resolver_tratamento_manual(request, pagamento_id):
    pagamento = get_object_or_404(
        Pagamento.objects.select_related("pedido__cliente"),
        pk=pagamento_id,
        status=Pagamento.StatusPagamento.TRATAMENTO_MANUAL,
    )
    if request.method == "POST":
        form = ResolverTratamentoManualForm(request.POST)
        if form.is_valid():
            desfecho = form.cleaned_data["desfecho"]
            rotulo = dict(ResolverTratamentoManualForm.Desfecho.choices)[desfecho]
            observacao = form.cleaned_data["observacao"]
            pagamento.resolucao_manual = (
                f"{rotulo}." + (f" {observacao}" if observacao else "")
            )
            pagamento.resolvido_em = timezone.now()
            pagamento.resolvido_por = request.user
            pagamento.status = (
                Pagamento.StatusPagamento.ESTORNADO
                if desfecho == ResolverTratamentoManualForm.Desfecho.REEMBOLSADO
                else Pagamento.StatusPagamento.PAGO
            )
            pagamento.save(
                update_fields=[
                    "status",
                    "resolucao_manual",
                    "resolvido_em",
                    "resolvido_por",
                ]
            )
            _auditar(
                request,
                "resolver_tratamento_manual",
                f"Pagamento #{pagamento.pk} de "
                f"{pagamento.pedido.cliente.nome_completo}: {rotulo}",
            )
            messages.success(request, "Pagamento resolvido e registrado.")
            return redirect("painel_tratamento_manual")
    else:
        form = ResolverTratamentoManualForm()
    return render(
        request,
        "profissional/resolver_manual.html",
        {"pagamento": pagamento, "form": form},
    )


# ---------------------------------------------------------------------------
# CRUD genérico simples (listar com busca/paginação, form, excluir)
# ---------------------------------------------------------------------------
def _crud_lista(request, queryset, template, contexto_extra=None):
    contexto = {"pagina": _paginar(request, queryset), "q": _busca(request)}
    if contexto_extra:
        contexto.update(contexto_extra)
    return render(request, template, contexto)


def _crud_form(request, form, titulo, voltar_url, acao_auditoria, descricao_fn):
    if request.method == "POST":
        if form.is_valid():
            objeto = form.save()
            _auditar(request, acao_auditoria, descricao_fn(objeto))
            messages.success(request, "Salvo.")
            return redirect(voltar_url)
    return render(
        request,
        "profissional/formulario.html",
        {"form": form, "titulo": titulo, "voltar_url": reverse(voltar_url)},
    )


def _crud_excluir(request, objeto, titulo, voltar_url, acao_auditoria, descricao):
    if request.method == "POST":
        objeto.delete()
        _auditar(request, acao_auditoria, descricao)
        messages.success(request, "Apagado.")
        return redirect(voltar_url)
    return render(
        request,
        "profissional/confirmar_exclusao.html",
        {
            "titulo": titulo,
            "objeto": objeto,
            "voltar_url": reverse(voltar_url),
            "aviso": "",
        },
    )


# --- Disponibilidade padrão -------------------------------------------------
@superusuario_required
def disponibilidades(request):
    q = _busca(request)
    itens = DisponibilidadePadrao.objects.all()
    if q:
        dias = [
            valor
            for valor, rotulo in DisponibilidadePadrao.DiaSemana.choices
            if q.lower() in rotulo.lower()
        ]
        itens = itens.filter(dia_semana__in=dias)
    return _crud_lista(request, itens, "profissional/disponibilidades.html")


@superusuario_required
def disponibilidade_nova(request):
    form = DisponibilidadePadraoForm(request.POST or None)
    return _crud_form(
        request, form, "Novo horário de atendimento",
        "painel_disponibilidades", "criar_disponibilidade", str,
    )


@superusuario_required
def disponibilidade_editar(request, pk):
    objeto = get_object_or_404(DisponibilidadePadrao, pk=pk)
    form = DisponibilidadePadraoForm(request.POST or None, instance=objeto)
    return _crud_form(
        request, form, "Editar horário de atendimento",
        "painel_disponibilidades", "editar_disponibilidade", str,
    )


@superusuario_required
def disponibilidade_excluir(request, pk):
    objeto = get_object_or_404(DisponibilidadePadrao, pk=pk)
    return _crud_excluir(
        request, objeto, "Apagar horário de atendimento",
        "painel_disponibilidades", "excluir_disponibilidade", str(objeto),
    )


# --- Feriados / folgas / imprevistos ---------------------------------------
def _conflitos_bloqueio(bloqueio):
    inicio = timezone.make_aware(
        datetime.combine(bloqueio.data_inicio, datetime.min.time())
    )
    fim = timezone.make_aware(
        datetime.combine(bloqueio.data_fim + timedelta(days=1), datetime.min.time())
    )
    itens = ItemAgendamento.objects.filter(
        data_hora_inicio__gte=inicio,
        data_hora_inicio__lt=fim,
        status__in=[
            ItemAgendamento.StatusItem.CONFIRMADO,
            ItemAgendamento.StatusItem.EM_REAGENDAMENTO,
        ],
    ).select_related("servico", "pedido__cliente")
    if bloqueio.hora_inicio and bloqueio.hora_fim:
        itens = [
            item
            for item in itens
            if timezone.localtime(item.data_hora_inicio).time() < bloqueio.hora_fim
            and timezone.localtime(item.data_hora_fim).time() > bloqueio.hora_inicio
        ]
    return list(itens)


@superusuario_required
def bloqueios(request):
    q = _busca(request)
    itens = BloqueioAgenda.objects.all()
    if q:
        itens = itens.filter(motivo__icontains=q)
    return _crud_lista(request, itens, "profissional/bloqueios.html")


def _bloqueio_form(request, form, titulo, acao):
    conflitos = []
    if request.method == "POST" and form.is_valid():
        bloqueio = form.save(commit=False)
        conflitos = _conflitos_bloqueio(bloqueio)
        if conflitos and request.POST.get("confirmar_conflito") != "1":
            messages.warning(
                request,
                f"Atenção: já existem {len(conflitos)} agendamento(s) "
                "confirmado(s) neste período. Eles NÃO serão cancelados "
                "automaticamente — fale com os clientes. Marque a "
                "confirmação abaixo para salvar mesmo assim.",
            )
        else:
            bloqueio.save()
            _auditar(request, acao, str(bloqueio))
            messages.success(request, "Folga/feriado salvo.")
            return redirect("painel_bloqueios")
    return render(
        request,
        "profissional/bloqueio_formulario.html",
        {
            "form": form,
            "titulo": titulo,
            "conflitos": conflitos,
            "voltar_url": reverse("painel_bloqueios"),
        },
    )


@superusuario_required
def bloqueio_novo(request):
    form = BloqueioAgendaForm(request.POST or None)
    return _bloqueio_form(request, form, "Nova folga / feriado", "criar_bloqueio")


@superusuario_required
def bloqueio_editar(request, pk):
    objeto = get_object_or_404(BloqueioAgenda, pk=pk)
    form = BloqueioAgendaForm(request.POST or None, instance=objeto)
    return _bloqueio_form(request, form, "Editar folga / feriado", "editar_bloqueio")


@superusuario_required
def bloqueio_excluir(request, pk):
    objeto = get_object_or_404(BloqueioAgenda, pk=pk)
    return _crud_excluir(
        request, objeto, "Apagar folga / feriado",
        "painel_bloqueios", "excluir_bloqueio", str(objeto),
    )


# --- Categorias -------------------------------------------------------------
@superusuario_required
def categorias(request):
    q = _busca(request)
    itens = CategoriaServico.objects.all()
    if q:
        itens = itens.filter(nome__icontains=q)
    return _crud_lista(request, itens, "profissional/categorias.html")


@superusuario_required
def categoria_nova(request):
    form = CategoriaServicoForm(request.POST or None)
    return _crud_form(
        request, form, "Nova categoria", "painel_categorias",
        "criar_categoria", str,
    )


@superusuario_required
def categoria_editar(request, pk):
    objeto = get_object_or_404(CategoriaServico, pk=pk)
    form = CategoriaServicoForm(request.POST or None, instance=objeto)
    return _crud_form(
        request, form, "Editar categoria", "painel_categorias",
        "editar_categoria", str,
    )


@superusuario_required
def categoria_excluir(request, pk):
    objeto = get_object_or_404(CategoriaServico, pk=pk)
    if objeto.servicos.exists():
        if request.method == "POST":
            objeto.ativo = False
            objeto.save(update_fields=["ativo"])
            _auditar(request, "desativar_categoria", str(objeto))
            messages.success(
                request,
                "Categoria desativada (ela tem serviços, então não foi "
                "apagada para não quebrar o histórico).",
            )
            return redirect("painel_categorias")
        return render(
            request,
            "profissional/confirmar_exclusao.html",
            {
                "titulo": "Desativar categoria",
                "objeto": objeto,
                "voltar_url": reverse("painel_categorias"),
                "aviso": (
                    "Esta categoria tem serviços cadastrados. Em vez de "
                    "apagar, ela será desativada e some do catálogo."
                ),
                "rotulo_botao": "Desativar",
            },
        )
    return _crud_excluir(
        request, objeto, "Apagar categoria", "painel_categorias",
        "excluir_categoria", str(objeto),
    )


# --- Serviços ---------------------------------------------------------------
@superusuario_required
def servicos(request):
    q = _busca(request)
    itens = Servico.objects.select_related("categoria").all()
    if q:
        itens = itens.filter(
            Q(nome__icontains=q) | Q(categoria__nome__icontains=q)
        )
    return _crud_lista(request, itens, "profissional/servicos.html")


@superusuario_required
def servico_novo(request):
    form = ServicoForm(request.POST or None, request.FILES or None)
    return _crud_form(
        request, form, "Novo serviço", "painel_servicos", "criar_servico", str
    )


@superusuario_required
def servico_editar(request, pk):
    objeto = get_object_or_404(Servico, pk=pk)
    form = ServicoForm(
        request.POST or None, request.FILES or None, instance=objeto
    )
    return _crud_form(
        request, form, "Editar serviço", "painel_servicos",
        "editar_servico", str,
    )


@superusuario_required
def servico_excluir(request, pk):
    objeto = get_object_or_404(Servico, pk=pk)
    if objeto.agendamentos.exists():
        if request.method == "POST":
            objeto.ativo = False
            objeto.save(update_fields=["ativo"])
            _auditar(request, "desativar_servico", str(objeto))
            messages.success(
                request,
                "Serviço desativado (ele tem agendamentos no histórico, "
                "então não foi apagado).",
            )
            return redirect("painel_servicos")
        return render(
            request,
            "profissional/confirmar_exclusao.html",
            {
                "titulo": "Desativar serviço",
                "objeto": objeto,
                "voltar_url": reverse("painel_servicos"),
                "aviso": (
                    "Este serviço já foi agendado alguma vez. Em vez de "
                    "apagar, ele será desativado e some do catálogo, "
                    "mantendo o histórico e o financeiro intactos."
                ),
                "rotulo_botao": "Desativar",
            },
        )
    return _crud_excluir(
        request, objeto, "Apagar serviço", "painel_servicos",
        "excluir_servico", str(objeto),
    )


# --- Parâmetros globais / dados institucionais ------------------------------
@superusuario_required
def configuracao(request):
    config = ConfiguracaoSistema.obter()
    if request.method == "POST":
        form = ConfiguracaoSistemaForm(
            request.POST, request.FILES, instance=config
        )
        if form.is_valid():
            form.save()
            _auditar(request, "editar_configuracao", "Parâmetros/dados institucionais")
            messages.success(request, "Configurações salvas.")
            return redirect("painel_configuracao")
    else:
        form = ConfiguracaoSistemaForm(instance=config)
    contexto = {
        "form": form,
        "config": config,
        "taxa_pix_percentual": getattr(settings, "PAGBANK_PIX_TAXA_PERCENTUAL", ""),
        "taxa_pix_fixa": getattr(settings, "PAGBANK_PIX_TAXA_FIXA", ""),
    }
    return render(request, "profissional/configuracao.html", contexto)


# --- Clientes e anamnese ----------------------------------------------------
@superusuario_required
def clientes(request):
    q = _busca(request)
    itens = Usuario.objects.filter(tipo=Usuario.TipoUsuario.CLIENTE).exclude(
        is_superuser=True
    )
    if q:
        itens = itens.filter(
            Q(nome_completo__icontains=q)
            | Q(telefone__icontains=q)
            | Q(email__icontains=q)
        )
    return _crud_lista(request, itens, "profissional/clientes.html")


@superusuario_required
def cliente_detalhe(request, pk):
    cliente = get_object_or_404(
        Usuario.objects.filter(tipo=Usuario.TipoUsuario.CLIENTE), pk=pk
    )
    itens = _preparar_itens(
        list(
            ItemAgendamento.objects.filter(pedido__cliente=cliente)
            .select_related("servico", "pedido")
            .prefetch_related("pedido__pagamentos")
            .order_by("-data_hora_inicio")[:50]
        )
    )
    sinais_pagos = Pagamento.objects.filter(
        pedido__cliente=cliente,
        tipo=Pagamento.TipoPagamento.SINAL_PIX,
        status=Pagamento.StatusPagamento.PAGO,
    ).aggregate(total=Sum("valor_sinal_liquido"))["total"] or 0
    total_concluido = ItemAgendamento.objects.filter(
        pedido__cliente=cliente,
        status=ItemAgendamento.StatusItem.CONCLUIDO,
    ).aggregate(total=Sum("preco_no_momento"))["total"] or 0
    contexto = {
        "cliente": cliente,
        "itens": itens,
        "whatsapp_link": _link_whatsapp(cliente.telefone),
        "sinais_pagos": sinais_pagos,
        "total_concluido": total_concluido,
        "tem_anamnese": FichaAnamnese.objects.filter(usuario=cliente).exists(),
    }
    return render(request, "profissional/cliente_detalhe.html", contexto)


@superusuario_required
def cliente_anamnese(request, pk):
    cliente = get_object_or_404(
        Usuario.objects.filter(tipo=Usuario.TipoUsuario.CLIENTE), pk=pk
    )
    ficha = FichaAnamnese.objects.filter(usuario=cliente).first()
    _auditar(
        request, "visualizar_anamnese", f"Ficha de {cliente.nome_completo}"
    )
    return render(
        request,
        "profissional/cliente_anamnese.html",
        {"cliente": cliente, "ficha": ficha},
    )


# --- Auditoria ---------------------------------------------------------------
@superusuario_required
def auditoria(request):
    registros = RegistroAcaoPainel.objects.select_related("usuario").all()
    return _crud_lista(request, registros, "profissional/auditoria.html")
