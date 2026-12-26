from django.urls import path

from ..views import ListaServicosAPIView, PerfilProfissionalAPIView

urlpatterns = [
    path(
        "servicos/",
        ListaServicosAPIView.as_view(),
        name="api_lista_servicos",
    ),
    path(
        "profissional/",
        PerfilProfissionalAPIView.as_view(),
        name="api_perfil_profissional",
    ),
]