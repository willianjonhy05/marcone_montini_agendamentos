"""Testes da revisão final de deployment (health check e upload)."""

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .validators import TAMANHO_MAXIMO_IMAGEM, validar_imagem_upload


class SaudeTest(TestCase):
    def test_saude_responde_ok_sem_login(self):
        resposta = self.client.get(reverse("saude"))
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"status": "ok"})


class ValidarImagemUploadTest(TestCase):
    def test_aceita_jpg_pequeno(self):
        arquivo = SimpleUploadedFile("foto.jpg", b"x" * 1024)
        validar_imagem_upload(arquivo)  # não levanta

    def test_recusa_acima_de_5mb(self):
        arquivo = SimpleUploadedFile(
            "foto.jpg", b"x" * (TAMANHO_MAXIMO_IMAGEM + 1)
        )
        with self.assertRaises(ValidationError):
            validar_imagem_upload(arquivo)

    def test_recusa_extensao_fora_da_lista(self):
        arquivo = SimpleUploadedFile("foto.gif", b"x" * 1024)
        with self.assertRaises(ValidationError):
            validar_imagem_upload(arquivo)
