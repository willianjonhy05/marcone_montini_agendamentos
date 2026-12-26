"""Validadores de upload de imagem (foto do profissional e dos serviços)."""

import os

from django.core.exceptions import ValidationError

TAMANHO_MAXIMO_IMAGEM = 5 * 1024 * 1024  # 5 MB
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}


def validar_imagem_upload(arquivo):
    """Recusa imagem acima de 5 MB ou fora de JPG/PNG/WebP.

    O ImageField já valida que o conteúdo é imagem de verdade (Pillow);
    aqui limitamos tamanho e extensão para não virar vetor de abuso nem
    peso morto no backup da pasta media/.
    """
    if arquivo.size > TAMANHO_MAXIMO_IMAGEM:
        raise ValidationError(
            "A imagem deve ter no máximo 5 MB. "
            "Reduza a foto e tente novamente."
        )
    extensao = os.path.splitext(arquivo.name or "")[1].lower()
    if extensao not in EXTENSOES_IMAGEM:
        raise ValidationError(
            "Formato de imagem não aceito. Use JPG, PNG ou WebP."
        )
