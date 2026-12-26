from django.urls import path

from ..views import profissional as painel

urlpatterns = [
    path("", painel.dashboard, name="painel_dashboard"),
    # Agenda
    path("agenda/", painel.agenda_dia, name="painel_agenda_dia"),
    path("agenda/semana/", painel.agenda_semana, name="painel_agenda_semana"),
    path("agenda/csv/", painel.agenda_dia_csv, name="painel_agenda_csv"),
    path(
        "agendamento/<int:item_id>/concluir/",
        painel.concluir_atendimento,
        name="painel_concluir",
    ),
    path(
        "agendamento/<int:item_id>/falta/",
        painel.marcar_falta,
        name="painel_falta",
    ),
    path(
        "agendamento/<int:item_id>/reagendar/",
        painel.reagendar_agendamento,
        name="painel_reagendar",
    ),
    path(
        "agendamento/<int:item_id>/cancelar/",
        painel.cancelar_agendamento,
        name="painel_cancelar",
    ),
    # Pendências
    path(
        "reagendamentos/",
        painel.solicitacoes_reagendamento,
        name="painel_solicitacoes",
    ),
    path(
        "reagendamentos/<int:solicitacao_id>/aprovar/",
        painel.aprovar_reagendamento,
        name="painel_aprovar_reagendamento",
    ),
    path(
        "reagendamentos/<int:solicitacao_id>/recusar/",
        painel.recusar_reagendamento,
        name="painel_recusar_reagendamento",
    ),
    path(
        "tratamento-manual/",
        painel.tratamento_manual,
        name="painel_tratamento_manual",
    ),
    path(
        "tratamento-manual/<int:pagamento_id>/resolver/",
        painel.resolver_tratamento_manual,
        name="painel_resolver_manual",
    ),
    # Horários de atendimento
    path("horarios/", painel.disponibilidades, name="painel_disponibilidades"),
    path("horarios/novo/", painel.disponibilidade_nova, name="painel_disponibilidade_nova"),
    path("horarios/<int:pk>/editar/", painel.disponibilidade_editar, name="painel_disponibilidade_editar"),
    path("horarios/<int:pk>/apagar/", painel.disponibilidade_excluir, name="painel_disponibilidade_excluir"),
    # Folgas / feriados
    path("folgas/", painel.bloqueios, name="painel_bloqueios"),
    path("folgas/nova/", painel.bloqueio_novo, name="painel_bloqueio_novo"),
    path("folgas/<int:pk>/editar/", painel.bloqueio_editar, name="painel_bloqueio_editar"),
    path("folgas/<int:pk>/apagar/", painel.bloqueio_excluir, name="painel_bloqueio_excluir"),
    # Categorias e serviços
    path("categorias/", painel.categorias, name="painel_categorias"),
    path("categorias/nova/", painel.categoria_nova, name="painel_categoria_nova"),
    path("categorias/<int:pk>/editar/", painel.categoria_editar, name="painel_categoria_editar"),
    path("categorias/<int:pk>/apagar/", painel.categoria_excluir, name="painel_categoria_excluir"),
    path("servicos/", painel.servicos, name="painel_servicos"),
    path("servicos/novo/", painel.servico_novo, name="painel_servico_novo"),
    path("servicos/<int:pk>/editar/", painel.servico_editar, name="painel_servico_editar"),
    path("servicos/<int:pk>/apagar/", painel.servico_excluir, name="painel_servico_excluir"),
    # Clientes
    path("clientes/", painel.clientes, name="painel_clientes"),
    path("clientes/<int:pk>/", painel.cliente_detalhe, name="painel_cliente_detalhe"),
    path("clientes/<int:pk>/anamnese/", painel.cliente_anamnese, name="painel_cliente_anamnese"),
    # Configuração e auditoria
    path("configuracao/", painel.configuracao, name="painel_configuracao"),
    path("auditoria/", painel.auditoria, name="painel_auditoria"),
]
