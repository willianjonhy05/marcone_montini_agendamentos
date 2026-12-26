"""Páginas públicas dos documentos legais.

Decisão de indexação: /privacidade/ e /termos/ são indexáveis (o
``base.html`` mantém ``noindex`` no restante do sistema, que é área de
agendamento). Documento legal público e encontrável é parte da
transparência com o cliente e não expõe nenhum dado pessoal. O canonical
usa a própria URL da requisição, sem presumir um domínio definitivo.
"""

from django.shortcuts import render
from django.views.decorators.http import require_GET

from ..documentos_legais import (
    DATA_VIGENCIA_DOCUMENTOS,
    VERSAO_POLITICA_PRIVACIDADE,
    VERSAO_TERMOS_USO,
)
from ..models import ConfiguracaoSistema


def _contexto(request, versao):
    config = ConfiguracaoSistema.obter()
    return {
        "config": config,
        "versao": versao,
        "vigencia": DATA_VIGENCIA_DOCUMENTOS,
        "canonical_url": request.build_absolute_uri(request.path),
        # Valores exibidos nos Termos vêm da configuração real do sistema,
        # para o texto nunca prometer prazo diferente do comportamento.
        "expiracao_reserva_minutos": config.tempo_expiracao_pix_minutos,
        "antecedencia_reagendamento_horas": (
            config.antecedencia_minima_reagendamento_horas
        ),
    }


@require_GET
def politica_privacidade(request):
    return render(
        request,
        "legal/privacidade.html",
        _contexto(request, VERSAO_POLITICA_PRIVACIDADE),
    )


@require_GET
def termos_uso(request):
    return render(
        request,
        "legal/termos.html",
        _contexto(request, VERSAO_TERMOS_USO),
    )
