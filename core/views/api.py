from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import ConfiguracaoSistema, Servico
from ..serializers import PerfilProfissionalSerializer, ServicoSerializer


class ListaServicosAPIView(APIView):
    """Retorna todos os serviços ativos com suas categorias e detalhes."""

    permission_classes = [AllowAny]

    def get(self, request):
        servicos = (
            Servico.objects.filter(
                ativo=True, categoria__ativo=True, exibir_publicamente=True
            )
            .select_related("categoria")
            .order_by("categoria__ordem_exibicao", "nome")
        )
        serializer = ServicoSerializer(
            servicos,
            many=True,
            context={"request": request},
        )
        return Response(serializer.data)


class PerfilProfissionalAPIView(APIView):
    """Retorna os dados institucionais e de contato do Marcone Montini."""

    permission_classes = [AllowAny]

    def get(self, request):
        config = ConfiguracaoSistema.obter()
        serializer = PerfilProfissionalSerializer(
            config,
            context={"request": request},
        )
        return Response(serializer.data)