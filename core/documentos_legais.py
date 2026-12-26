"""Versões vigentes dos documentos legais do sistema de agendamentos.

Fonte única da verdade: as páginas /privacidade/ e /termos/ exibem estas
versões, e cada aceite/consentimento grava a versão aceita junto da data.
Ao alterar qualquer texto de forma relevante:

1. suba a versão do documento alterado (ex.: "1.0" -> "1.1");
2. atualize DATA_VIGENCIA_DOCUMENTOS;
3. os aceites antigos continuam registrados com a versão que a pessoa
   aceitou — nada é reescrito retroativamente.
"""

from django.utils.functional import lazy
from django.utils.html import format_html

# format_html preguiçoso: permite montar labels com reverse_lazy sem
# avaliar a URL na importação (o que criaria import circular com urls).
format_html_lazy = lazy(format_html, str)

VERSAO_POLITICA_PRIVACIDADE = "1.0"
VERSAO_TERMOS_USO = "1.0"
DATA_VIGENCIA_DOCUMENTOS = "26 de dezembro de 2026"

# Valores gravados nos campos *_versao dos aceites/consentimentos.
VERSAO_CONSENTIMENTO_DADOS = f"privacidade-{VERSAO_POLITICA_PRIVACIDADE}"
VERSAO_CONSENTIMENTO_SAUDE = f"privacidade-{VERSAO_POLITICA_PRIVACIDADE}"
VERSAO_ACEITE_TERMOS = f"termos-{VERSAO_TERMOS_USO}"

# Compatibilidade com o nome usado antes deste pacote.
VERSAO_CONSENTIMENTO = VERSAO_CONSENTIMENTO_DADOS
