from django.urls import path

from ..views import cadastro_cliente, login_view, logout_view, trocar_senha

urlpatterns = [
    path("cadastro/", cadastro_cliente, name="cadastro_cliente"),
    path("login/", login_view, name="login"),
    path("logout/", logout_view, name="logout"),
    path("trocar-senha/", trocar_senha, name="trocar_senha"),
]