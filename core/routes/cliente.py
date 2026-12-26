from django.urls import path

from ..views import (
    adicionar_servico_pedido,
    detalhar_agendamento,
    editar_anamnese,
    editar_perfil,
    historico_agendamentos,
    imprimir_agendamento,
    listar_servicos,
    meu_perfil,
    minha_anamnese,
    realizar_pagamento,
    confirmacao_pedido,
    remover_item_pedido,
    servicos_selecionados,
    solicitar_reagendamento,
    cancelar_pedido_em_aberto,
    reativar_pedido_expirado,
    horarios_livres_servico
)

urlpatterns = [
 
    # Serviços e Carrinho
    path("servicos/", listar_servicos, name="listar_servicos"),
    path(
        "servicos/<int:servico_id>/agendar/",
        adicionar_servico_pedido,
        name="adicionar_servico_pedido",
    ),
    path(
        "servicos/<int:servico_id>/horarios-livres/",
        horarios_livres_servico,
        name="horarios_livres_servico",
    ),
    path(
        "meu-agendamento/",
        servicos_selecionados,
        name="servicos_selecionados",
    ),
    path(
        "meu-agendamento/item/<int:item_id>/remover/",
        remover_item_pedido,
        name="remover_item_pedido",
    ),
    path(
        "meu-agendamento/cancelar/",
        cancelar_pedido_em_aberto,
        name="cancelar_pedido_em_aberto",
    ),
    # Pagamento Pix (50%)
    path("pagamento/", realizar_pagamento, name="realizar_pagamento"),
    path(
        "pedido/<uuid:codigo_unico>/confirmacao/",
        confirmacao_pedido,
        name="confirmacao_pedido",
    ),
    # Histórico, Detalhes, Impressão/PDF e Reagendamento
    path(
        "meus-agendamentos/",
        historico_agendamentos,
        name="historico_agendamentos",
    ),
    path(
        "meus-agendamentos/<int:item_id>/",
        detalhar_agendamento,
        name="detalhar_agendamento",
    ),
    path(
        "meus-agendamentos/<int:item_id>/imprimir/",
        imprimir_agendamento,
        name="imprimir_agendamento",
    ),
    path(
        "meus-agendamentos/pedido/<int:pedido_id>/reativar/",
        reativar_pedido_expirado,
        name="reativar_pedido_expirado",
    ),
    path(
        "meus-agendamentos/<int:item_id>/reagendar/",
        solicitar_reagendamento,
        name="solicitar_reagendamento",
    ),
    # Perfil e Anamnese
    path("perfil/", meu_perfil, name="meu_perfil"),
    path("perfil/editar/", editar_perfil, name="editar_perfil"),
    path("anamnese/", minha_anamnese, name="minha_anamnese"),
    path("anamnese/editar/", editar_anamnese, name="editar_anamnese"),

]