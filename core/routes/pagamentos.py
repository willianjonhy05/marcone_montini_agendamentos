from django.urls import path
from ..views.pagamentos import webhook_pagbank, status_pagamento_pedido

urlpatterns = [
    path(
        "webhook/pagbank/",
        webhook_pagbank,
        name="webhook_pagbank",
    ),
    path(
        "status/<uuid:codigo_unico>/",
        status_pagamento_pedido,
        name="status_pagamento_pedido",
    ),
]