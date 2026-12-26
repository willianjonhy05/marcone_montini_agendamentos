"""
URL configuration for setup project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import path, re_path, include

from core.views.cliente import listar_servicos
from django.conf.urls.static import static
from django.views.static import serve
from django.conf import settings

def saude(request):
    """Health check para o Docker/Nginx: app de pé e banco respondendo."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "erro", "banco": "indisponivel"}, status=503)
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path('saude/', saude, name='saude'),
    path('', listar_servicos, name='home'),
    path('admin/', admin.site.urls),
    path('autenticacao/', include('core.routes.autenticacao')),
    path('pagamentos/', include('core.routes.pagamentos')),
    path('api/', include('core.routes.api')),
    path('cliente/', include('core.routes.cliente')),
    path('painel/', include('core.routes.profissional')),
    path('', include('core.routes.legal')),
]


if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # Estáticos: WhiteNoise. Mídia: ideal é o Nginx servir /media/ direto
    # do volume; esta rota é o fallback para não quebrar a foto sem Nginx.
    urlpatterns += [
        re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    ]