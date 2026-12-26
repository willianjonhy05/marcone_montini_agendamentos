# Marcone Montini — Sistema de Agendamentos

Agendamento online de massoterapia com sinal de **50% via Pix (PagBank)** e
restante presencial. A taxa do Pix é **acrescida ao valor** pago pelo
cliente, para o profissional receber os 50% líquidos — a conta aparece
transparente na tela antes de gerar o Pix.

Stack: Django 6.1 + DRF, SQLite em desenvolvimento (PostgreSQL
recomendado em produção), templates na identidade grafite/marfim/dourado.

## Como rodar (desenvolvimento)

```bash
python -m venv venv
# Windows: venv\Scripts\activate | Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
python manage.py migrate
python manage.py seed_tudo  # categorias, serviços e grade seg–sáb 8–19 / dom 9–14
python manage.py createsuperuser
python manage.py runserver
```

- Site/agendamento: http://127.0.0.1:8000/
- Admin: http://127.0.0.1:8000/admin/
- API pública (landing): `/api/servicos/` e `/api/profissional/`
- Testes: `python manage.py test core`

## Regras de negócio

- Sinal de 50% via Pix no ato; restante presencial no dia.
- Taxa do Pix repassada: cobrança = teto((sinal + taxa fixa) /
  (1 − taxa percentual)). Configure em `PAGBANK_PIX_TAXA_PERCENTUAL` /
  `PAGBANK_PIX_TAXA_FIXA` no `.env`. A página oficial do Checkout PagBank
  divulga 1,89% no Pix, com variação por plano/negociação — **confira a
  taxa real no painel da conta** (Vendas > Taxas e Tarifas).
  Exemplo: serviço de R$ 120,00 → sinal R$ 60,00 → Pix de R$ 61,16
  (taxa de R$ 1,16) → restante presencial de R$ 60,00.
- Horário reservado por `PIX_RESERVA_EXPIRACAO_MINUTOS` (padrão 15)
  aguardando o Pix; vencido, libera para outro cliente.
- Confirmação **só** pelo webhook autenticado do PagBank (assinatura
  `x-authenticity-token` = SHA-256 de `{token}-{corpo bruto}`, conforme a
  documentação oficial) com reconsulta do pedido na API. Pix pago após a
  expiração vai para **tratamento manual** (reembolso/reagendamento), nunca
  confirma por cima de horário revendido.
- Terapias quentes nascem com `exibir_publicamente=False` (fora da API e
  do catálogo online, só WhatsApp). Para expor, ligue o interruptor no
  admin em Serviços — o seed não desfaz o ajuste manual.
- LGPD: consentimento datado no cadastro (dados/CPF) e na ficha de saúde
  (dado sensível); CPF só para a cobrança, nunca na API pública.

## PagBank: sandbox e homologação

1. Crie o token de sandbox no Portal do Desenvolvedor do PagBank e ponha
   em `PAGBANK_TOKEN` no `.env` (nunca no código/repo).
2. `PAGBANK_BASE_URL=https://sandbox.api.pagseguro.com` e
   `PAGBANK_WEBHOOK_URL` apontando para a URL pública HTTPS do webhook
   (`/pagamentos/webhook/pagbank/`); em dev, use um túnel (ex.: ngrok).
3. Teste o fluxo completo no sandbox: gerar Pix, pagar, receber webhook,
   conferir a confirmação e os eventos em Admin > Eventos de Webhook.
4. Solicite a **homologação** ao PagBank com os logs de request/response —
   prazo de até 4 dias úteis. Só depois troque para
   `https://api.pagseguro.com` com o token de produção da conta do
   Marcone (que precisa ter chave Pix ativa).

Documentação oficial: developer.pagbank.com.br (criar pedido, webhooks,
confirmar autenticidade da notificação, solicitar homologação, ambientes).

## Produção (resumo)

- `DEBUG=False`, `SECRET_KEY` forte, `ALLOWED_HOSTS` do domínio,
  `SECURE_SSL_REDIRECT=True`, HTTPS obrigatório (webhook/Pix).
- PostgreSQL, backup do banco, `collectstatic` servido pelo servidor web.
- Cron a cada poucos minutos:
  `python manage.py expirar_pedidos_vencidos` e
  `python manage.py reconciliar_pagamentos_pagbank`.
- Área de agendamento com `noindex` (a landing é a página indexável).
- Repositório **privado**: contém a lógica do negócio do cliente.

Desenvolvido pela Primeira Classe Desenvolvimento de Sistemas.
