import contextlib
from datetime import datetime, timedelta, date

from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from ..models import (
    BloqueioAgenda,
    ConfiguracaoSistema,
    DisponibilidadePadrao,
    ItemAgendamento,
    Pagamento,
    Pedido,
    TravaAgenda,
)


@contextlib.contextmanager
def trava_agenda():
    """Serializa quem ocupa horário (reserva, reagendamento, confirmação).

    Dentro da transação, bloqueia a linha única de TravaAgenda
    (select_for_update no PostgreSQL) e escreve nela — no SQLite, onde
    select_for_update é ignorado, a escrita adquire a trava de escrita do
    banco e serializa os concorrentes. Quem chama deve reverificar a
    disponibilidade DENTRO deste bloco, antes de gravar o item.
    """
    with transaction.atomic():
        try:
            with transaction.atomic():
                TravaAgenda.objects.get_or_create(pk=1)
        except IntegrityError:
            pass
        trava = TravaAgenda.objects.select_for_update().get(pk=1)
        TravaAgenda.objects.filter(pk=trava.pk).update(
            contador=F("contador") + 1
        )
        yield


def expirar_pedidos_vencidos() -> int:
    """Marca pedidos aguardando pagamento vencidos e libera os horários."""
    agora = timezone.now()
    vencidos = Pedido.objects.filter(
        status=Pedido.StatusPedido.AGUARDANDO_PAGAMENTO,
        expira_em__lte=agora,
    )
    total = 0
    for pedido in vencidos:
        pedido.status = Pedido.StatusPedido.EXPIRADO
        pedido.save(update_fields=["status"])
        pedido.itens.filter(
            status=ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO
        ).update(status=ItemAgendamento.StatusItem.CANCELADO)
        pedido.pagamentos.filter(
            status=Pagamento.StatusPagamento.PENDENTE
        ).update(status=Pagamento.StatusPagamento.EXPIRADO)
        total += 1
    return total


def verificar_horario_disponivel(
    data_hora_inicio: datetime,
    duracao_minutos: int,
    ignorar_item_id: int | None = None,
    ignorar_pedido_id: int | None = None,
) -> tuple[bool, str]:
    """
    Valida se um horário está livre considerando:
    - Não estar no passado
    - Grade semanal (DisponibilidadePadrao)
    - Bloqueios pontuais (BloqueioAgenda)
    - Outros agendamentos ativos + buffer de higienização
    """
    agora = timezone.now()
    if timezone.is_naive(data_hora_inicio):
        data_hora_inicio = timezone.make_aware(data_hora_inicio)

    if data_hora_inicio <= agora:
        return False, "Não é possível agendar em um horário que já passou."

    config = ConfiguracaoSistema.obter()
    buffer = timedelta(minutes=config.buffer_higienizacao_minutos)
    data_hora_fim = data_hora_inicio + timedelta(minutes=duracao_minutos)

    inicio_local = timezone.localtime(data_hora_inicio)
    fim_local = timezone.localtime(data_hora_fim)
    dia_semana = inicio_local.weekday()

    # 1. Verifica se cabe dentro da grade semanal do dia
    disponibilidades = DisponibilidadePadrao.objects.filter(
        dia_semana=dia_semana,
        ativo=True,
    )
    cabe_na_grade = any(
        d.hora_inicio <= inicio_local.time()
        and fim_local.time() <= d.hora_fim
        for d in disponibilidades
    )
    if not cabe_na_grade:
        return False, "O horário selecionado está fora do expediente disponível."

    # 2. Verifica bloqueios de agenda (feriados/folgas)
    data_ref = inicio_local.date()
    bloqueios = BloqueioAgenda.objects.filter(
        data_inicio__lte=data_ref,
        data_fim__gte=data_ref,
    )
    for b in bloqueios:
        if not b.hora_inicio and not b.hora_fim:
            return False, f"Data indisponível ({b.motivo or 'agenda fechada'})."
        if (
            b.hora_inicio
            and b.hora_fim
            and inicio_local.time() < b.hora_fim
            and fim_local.time() > b.hora_inicio
        ):
            return False, f"Horário bloqueado ({b.motivo or 'indisponível'})."

    # 3. Verifica conflito com outros agendamentos (incluindo buffer)
    # Ignora pedidos AGUARDANDO_PAGAMENTO que já passaram de expira_em
    itens_ativos = ItemAgendamento.objects.filter(
        Q(
            status__in=[
                ItemAgendamento.StatusItem.CONFIRMADO,
                ItemAgendamento.StatusItem.EM_REAGENDAMENTO,
            ]
        )
        | Q(
            status=ItemAgendamento.StatusItem.AGUARDANDO_PAGAMENTO,
            pedido__expira_em__gt=agora,
        )
    )
    if ignorar_item_id:
        itens_ativos = itens_ativos.exclude(pk=ignorar_item_id)
    if ignorar_pedido_id:
        itens_ativos = itens_ativos.exclude(pedido_id=ignorar_pedido_id)

    conflito = itens_ativos.filter(
        data_hora_inicio__lt=(data_hora_fim + buffer),
        data_hora_fim__gt=(data_hora_inicio - buffer),
    ).exists()

    if conflito:
        return (
            False,
            "Este horário já está reservado ou muito próximo de outro "
            "atendimento (intervalo de higienização).",
        )

    return True, ""


def listar_horarios_livres(
    data_ref: date,
    duracao_minutos: int,
    passo_minutos: int = 30,
) -> list[str]:
    """
    Retorna uma lista de horários livres no formato 'HH:MM' para uma data
    e duração de serviço específicas.
    """
    dia_semana = data_ref.weekday()
    disponibilidades = DisponibilidadePadrao.objects.filter(
        dia_semana=dia_semana,
        ativo=True,
    ).order_by("hora_inicio")

    if not disponibilidades.exists():
        return []

    tz_local = timezone.get_current_timezone()
    horarios_livres = []

    for disp in disponibilidades:
        atual = timezone.make_aware(
            datetime.combine(data_ref, disp.hora_inicio),
            tz_local,
        )
        limite = timezone.make_aware(
            datetime.combine(data_ref, disp.hora_fim),
            tz_local,
        )

        while atual + timedelta(minutes=duracao_minutos) <= limite:
            disponivel, _ = verificar_horario_disponivel(
                data_hora_inicio=atual,
                duracao_minutos=duracao_minutos,
            )
            if disponivel:
                horarios_livres.append(atual.strftime("%H:%M"))
            atual += timedelta(minutes=passo_minutos)

    return horarios_livres