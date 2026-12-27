import re

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods, require_POST

from ..forms import CadastroClienteForm, LoginForm, TrocarSenhaForm


@require_http_methods(["GET", "POST"])
def cadastro_cliente(request):
    """Cadastro público exclusivo para clientes."""
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        dados = request.POST.copy()
        if "cpf" in dados:
            dados["cpf"] = re.sub(r"\D", "", dados.get("cpf", ""))
        if "telefone" in dados:
            tel = re.sub(r"\D", "", dados.get("telefone", ""))
            if len(tel) in (12, 13) and tel.startswith("55"):
                tel = tel[2:]
            dados["telefone"] = tel
        form = CadastroClienteForm(dados)
        if form.is_valid():
            usuario = form.save()
            login(request, usuario)
            messages.success(
                request,
                f"Bem-vindo(a), {usuario.nome_completo}! Cadastro realizado com sucesso.",
            )
            return redirect("home")
        messages.error(request, "Verifique os erros no formulário abaixo.")
    else:
        form = CadastroClienteForm()

    return render(request, "autenticacao/cadastro.html", {"form": form})


@require_http_methods(["GET", "POST"])
def login_view(request):
    """Autenticação de clientes e profissional por e-mail."""
    if request.user.is_authenticated:
        if request.user.eh_profissional:
            return redirect("painel_dashboard")
        return redirect("listar_servicos")

    next_url = request.GET.get("next") or request.POST.get("next") or ""

    if request.method == "POST":
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            usuario = form.get_user()
            login(request, usuario)

            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)

            if usuario.eh_profissional:
                return redirect("painel_dashboard")
            return redirect("listar_servicos")
    else:
        form = LoginForm(request=request)

    return render(
        request,
        "autenticacao/login.html",
        {"form": form, "next": next_url},
    )

@require_POST
def logout_view(request):
    """Encerra a sessão do usuário via POST."""
    logout(request)
    messages.info(request, "Você saiu da sua conta.")
    return redirect("login")

@login_required
@require_http_methods(["GET", "POST"])
def trocar_senha(request):
    """Permite ao cliente alterar sua senha sem perder a sessão ativa."""
    if request.method == "POST":
        form = TrocarSenhaForm(user=request.user, data=request.POST)
        if form.is_valid():
            usuario = form.save()
            # Mantém o usuário logado após a troca
            update_session_auth_hash(request, usuario)
            messages.success(request, "Senha alterada com sucesso!")
            return redirect("meu_perfil")
        messages.error(request, "Verifique os erros abaixo.")
    else:
        form = TrocarSenhaForm(user=request.user)

    return render(request, "autenticacao/trocar_senha.html", {"form": form})