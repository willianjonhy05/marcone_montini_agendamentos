from django.db import models
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_validacao_upload_imagem"),
    ]

    operations = [
        migrations.AddField(
            model_name="usuario",
            name="asaas_customer_id",
            field=models.CharField(
                blank=True,
                help_text="ID do cliente no Asaas (reaproveitado nas cobranças).",
                max_length=60,
            ),
        ),
        migrations.AddField(
            model_name="eventowebhook",
            name="evento_id",
            field=models.CharField(
                blank=True,
                db_index=True,
                help_text="ID do evento no gateway (idempotência de reentrega).",
                max_length=120,
            ),
        ),
        migrations.AlterField(
            model_name="pagamento",
            name="gateway_id",
            field=models.CharField(
                blank=True,
                help_text="ID da cobrança retornado pelo gateway (Asaas).",
                max_length=120,
            ),
        ),
        migrations.AlterField(
            model_name="pagamento",
            name="pix_qr_code_url",
            field=models.TextField(
                blank=True,
                help_text="Imagem do QR Code Pix (data URI base64 do Asaas).",
            ),
        ),
        migrations.AddConstraint(
            model_name="pagamento",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("gateway_id", ""),
                    _negated=True,
                ),
                fields=("gateway_id",),
                name="pagamento_gateway_id_unico",
            ),
        ),
    ]
