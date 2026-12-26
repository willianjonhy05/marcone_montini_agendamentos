from django.urls import path

from ..views.legal import politica_privacidade, termos_uso

urlpatterns = [
    path("privacidade/", politica_privacidade, name="politica_privacidade"),
    path("termos/", termos_uso, name="termos_uso"),
]
