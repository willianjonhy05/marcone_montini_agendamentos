from django.urls import path
from ..views.pagamentos import webhook_asaas, status_pagamento_pedido

urlpatterns = [
    path(
        "webhook/asaas/",
        webhook_asaas,
        name="webhook_asaas",
    ),
    path(
        "status/<uuid:codigo_unico>/",
        status_pagamento_pedido,
        name="status_pagamento_pedido",
    ),
]