from django.conf import settings
from django.db import models


class RegistroAcaoPainel(models.Model):
    """Auditoria simples das ações sensíveis do painel do profissional.

    Registra quem fez, o quê e quando (cancelamentos, reagendamentos,
    exclusões, resolução de pagamento manual, edição de parâmetros...).
    Não guarda dado de saúde nem dado pessoal de cliente além do nome
    citado na descrição da ação.
    """

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acoes_painel",
    )
    acao = models.CharField(max_length=60)
    descricao = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Registro de Ação do Painel"
        verbose_name_plural = "Registros de Ações do Painel"
        ordering = ["-criado_em"]

    def __str__(self):
        quem = self.usuario.nome_completo if self.usuario else "—"
        return f"{self.criado_em:%d/%m/%Y %H:%M} · {quem} · {self.acao}"
