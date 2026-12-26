# Marcone Montini — Sistema de Agendamentos

Agendamento online de massoterapia em Teresina/PI, com sinal de **50% via
Pix (PagBank)** no ato do agendamento e restante presencial. A taxa do Pix
é **acrescida ao valor** cobrado do cliente, para o profissional receber
os 50% líquidos — a conta aparece transparente na tela antes de gerar o
Pix.

> ⚠️ **Repositório privado.** Este código contém a lógica do negócio do
> cliente (regras de sinal, catálogo, textos legais). Mantenha o repo
> privado e nunca commite `.env`, tokens ou dados de clientes.

## Stack

- Django 6.1 + Django REST Framework, templates server-side
- SQLite em desenvolvimento; **PostgreSQL em produção**
- Gunicorn + WhiteNoise; deployment recomendado: **VPS com Docker**
  (`Dockerfile` + `docker-compose.yml` neste repo), Nginx na frente
  terminando o HTTPS
- Identidade grafite `#262425` / marfim / dourado `#C6A15B`, mobile-first
- Fuso `America/Fortaleza`, idioma pt-BR

## Funcionalidades

### Cliente

- Catálogo de serviços e agendamento com horários livres reais
  (grade padrão, folgas/feriados, buffer de higienização e duração)
- Cadastro com consentimento LGPD datado; ficha de saúde (anamnese) com
  consentimento específico para dado sensível
- Pagamento do sinal via Pix com QR Code, copia-e-cola, contagem da
  expiração da reserva e valores discriminados (serviço, sinal, taxa,
  total no Pix, restante presencial)
- Histórico, reagendamento (com aprovação do profissional) e
  cancelamento de reserva não paga
- Política de Privacidade (`/privacidade/`) e Termos de Uso (`/termos/`),
  versão 1.0, com aceite registrado por data e versão

### Profissional (painel `/painel/`, só superusuário)

- Dashboard: hoje, próximos, sinais recebidos, pendências
- Agenda do dia / semana / dia escolhido, com CSV e impressão
- Concluir atendimento (baixa do restante), marcar falta, reagendar,
  cancelar com motivo
- Pendências: aprovar/recusar reagendamentos e fila de pagamentos em
  tratamento manual (Pix tardio/divergente)
- CRUDs com busca e paginação: horários de atendimento,
  folgas/feriados, categorias e serviços (interruptor “aparece no site /
  só WhatsApp” — terapias quentes nascem ocultas do catálogo online)
- Clientes: perfil, histórico, totais e ficha de saúde em leitura
- Configurações: dados institucionais, foto do profissional e parâmetros
- Histórico de ações (auditoria), incluindo visualização de anamnese

### API pública (landing page)

- `GET /api/servicos/` — serviços exibidos publicamente
- `GET /api/profissional/` — nome, `foto_url` (URL absoluta ou `null`),
  biografia, Instagram, WhatsApp e endereço
- `GET /saude/` — health check (`{"status": "ok"}`, 503 se o banco cair)

## Regras de negócio

- Sinal de 50% via Pix no ato; restante presencial no dia.
- Taxa do Pix repassada: cobrança = teto((sinal + taxa fixa) /
  (1 − taxa percentual)), arredondando para cima em centavos para o
  líquido nunca ficar abaixo dos 50%. Configure em
  `PAGBANK_PIX_TAXA_PERCENTUAL` / `PAGBANK_PIX_TAXA_FIXA` no `.env`.
  A página oficial do Checkout PagBank divulga 1,89% no Pix, com variação
  por plano/negociação — **confira a taxa real no painel da conta**
  (Vendas > Taxas e Tarifas) e ajuste. Exemplo: serviço de R$ 120,00 →
  sinal R$ 60,00 → Pix de R$ 61,16 (taxa de R$ 1,16) → restante
  presencial de R$ 60,00.
- Horário reservado por `PIX_RESERVA_EXPIRACAO_MINUTOS` (padrão 15)
  aguardando o Pix; vencido, libera para outro cliente.
- Confirmação **só** pelo webhook autenticado do PagBank (assinatura
  `x-authenticity-token` = SHA-256 de `{token}-{corpo bruto}`, conforme a
  documentação oficial) com reconsulta do pedido na API. Pix pago após a
  expiração, com valor divergente ou horário revendido vai para
  **tratamento manual**, nunca confirma por cima de horário revendido.
- Trava transacional + constraint no banco contra double-booking.
- Terapias quentes nascem com `exibir_publicamente=False` (fora da API e
  do catálogo online, só WhatsApp). Para expor, ligue o interruptor no
  painel/admin — o seed não desfaz o ajuste manual.
- LGPD: consentimento datado no cadastro e na ficha de saúde; CPF só
  para a cobrança, nunca na API pública nem em log; anamnese só no
  painel do profissional.

## Como rodar (desenvolvimento)

```bash
python -m venv venv
# Windows: venv\Scripts\activate | Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
python manage.py migrate
python manage.py seed_tudo  # categorias, 16 serviços e grade seg–sáb 8–19 / dom 9–14
python manage.py createsuperuser
python manage.py runserver
```

- Site/agendamento: http://127.0.0.1:8000/
- Painel do profissional: http://127.0.0.1:8000/painel/ (superusuário)
- Admin do Django: http://127.0.0.1:8000/admin/
- Testes: `python manage.py test core` (48 testes)

Os seeds são idempotentes: rodar de novo atualiza o catálogo sem duplicar
e sem desfazer ajustes manuais (ex.: exposição das terapias quentes).

## Variáveis de ambiente

Todas estão documentadas em `.env.example`. As essenciais:

| Variável | Para quê |
| --- | --- |
| `SECRET_KEY` | Chave secreta do Django (forte e única em produção) |
| `DEBUG` | `True` só em desenvolvimento |
| `ALLOWED_HOSTS` | Domínios aceitos, separados por vírgula |
| `PAGBANK_TOKEN` | Token PagBank (sandbox ou produção) — nunca no repo |
| `PAGBANK_BASE_URL` | Sandbox ou produção (ver abaixo) |
| `PAGBANK_WEBHOOK_URL` | URL pública HTTPS do webhook |
| `PAGBANK_PIX_TAXA_PERCENTUAL` / `PAGBANK_PIX_TAXA_FIXA` | Taxa repassada ao cliente |
| `PIX_RESERVA_EXPIRACAO_MINUTOS` | Tempo de reserva aguardando o Pix |
| `POSTGRES_DB` / `USER` / `PASSWORD` / `HOST` / `PORT` | Banco em produção (sem `POSTGRES_DB`, usa SQLite) |
| `EMAIL_HOST` e afins | SMTP do aviso de Pix em tratamento manual |
| `EMAIL_ADMIN` | Quem recebe esse aviso |
| `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` | Landing em outro domínio |
| `SECURE_SSL_REDIRECT` / `TRUST_PROXY_SSL_HEADER` | HTTPS atrás do Nginx |

## PagBank: sandbox, webhook e homologação

1. Crie o token de sandbox no Portal do Desenvolvedor do PagBank e ponha
   em `PAGBANK_TOKEN` no `.env` (nunca no código/repo).
2. `PAGBANK_BASE_URL=https://sandbox.api.pagseguro.com` e
   `PAGBANK_WEBHOOK_URL` apontando para a URL pública HTTPS do webhook
   (`/pagamentos/webhook/pagbank/`); em dev, use um túnel (ex.: ngrok).
3. Teste o fluxo completo no sandbox: gerar Pix, pagar, receber webhook,
   conferir a confirmação e os eventos em Admin > Eventos de Webhook.
4. Solicite a **homologação** ao PagBank com os logs de request/response —
   prazo de até **4 dias úteis**. Só depois troque para
   `https://api.pagseguro.com` com o token de produção da conta do
   Marcone (que precisa ter chave Pix ativa) e ajuste a taxa real.

Documentação oficial: developer.pagbank.com.br (criar pedido, webhooks,
confirmar autenticidade da notificação, solicitar homologação, ambientes).

## Deployment (VPS com Docker)

Pré-requisitos: VPS com Docker e Docker Compose, domínio apontando para
a VPS e Nginx (ou equivalente) no host para o HTTPS.

```bash
git clone <repo> marcone-agendamentos && cd marcone-agendamentos
cp .env.example .env
# Edite o .env com a seção de PRODUÇÃO: DEBUG=False, SECRET_KEY forte,
# ALLOWED_HOSTS/CSRF do domínio, POSTGRES_*, EMAIL_*, PagBank.
docker compose up -d --build
docker compose exec web python manage.py seed_tudo        # só na 1ª vez
docker compose exec web python manage.py createsuperuser  # conta do Marcone
curl http://127.0.0.1:8000/saude/                          # {"status": "ok"}
```

O container `web` roda `migrate` + `collectstatic` na subida e serve via
Gunicorn em `127.0.0.1:8000` (só localhost; quem expõe é o Nginx). O
banco PostgreSQL e as pastas `media/` (foto do profissional) e
`staticfiles/` ficam em volumes Docker.

Nginx no host (resumo): certificado HTTPS (Let's Encrypt), proxy de `/`
para `127.0.0.1:8000` repassando `X-Forwarded-Proto`, e `/media/`
servido direto do volume. Com `SECURE_SSL_REDIRECT=True` e
`TRUST_PROXY_SSL_HEADER=True` no `.env`, cookies seguros e HSTS ligam
sozinhos. Confira com
`docker compose exec web python manage.py check --deploy`.

Atualização de versão:

```bash
git pull
docker compose up -d --build   # migrate roda na subida do container
```

### Operação

- **Cron** (no host, a cada poucos minutos):

  ```cron
  */5 * * * * cd /caminho/marcone-agendamentos && docker compose exec -T web python manage.py expirar_pedidos_vencidos
  */15 * * * * cd /caminho/marcone-agendamentos && docker compose exec -T web python manage.py reconciliar_pagamentos_pagbank
  ```

- **Backup diário** do banco e da mídia, para fora da VPS:

  ```bash
  docker compose exec -T db pg_dump -U marcone marcone_agendamentos | gzip > backup-$(date +%F).sql.gz
  docker run --rm -v marcone-agendamentos_media:/media -v "$PWD":/backup alpine tar czf /backup/media-$(date +%F).tar.gz -C / media
  ```

  Restauração: `gunzip -c backup.sql.gz | docker compose exec -T db psql -U marcone marcone_agendamentos`
  e descompactar o tar da mídia no volume. Teste a restauração antes de
  precisar dela.
- **Logs**: `docker compose logs -f web` (sem dado sensível).
- Área de agendamento com `noindex`; `/privacidade/` e `/termos/` são
  indexáveis de propósito (transparência).

## Checklist pré-lançamento

Código pronto não é lançamento pronto. Antes de abrir para clientes:

- [ ] Repositório **privado** no GitHub
- [ ] Domínio definitivo definido e HTTPS ativo
- [ ] Conta PagBank do Marcone com chave Pix ativa; token de produção
- [ ] Homologação PagBank aprovada (até 4 dias úteis após o sandbox)
- [ ] Taxa real do Pix conferida no painel e ajustada no `.env`
- [ ] Placeholders `[CONFIRMAR COM O MARCONE]` resolvidos nos textos
      legais: razão social/CNPJ, e-mail de privacidade, regra de
      cancelamento/reembolso do sinal, validade do crédito após falta,
      tolerância de atraso, idade mínima, formas de pagamento do
      restante, provedor de hospedagem e retenção dos registros
      (recomendável revisão de advogado)
- [ ] Foto real do profissional subida pelo painel e conferida na API
- [ ] Grade de horários, serviços, preços e durações validados com ele;
      atendimento em Timon confirmado ou removido dos textos
- [ ] Decisão sobre expor ou não as terapias quentes no catálogo online
- [ ] Superusuário do Marcone criado com senha forte; conta de teste
      removida
- [ ] Backup agendado e restauração testada
- [ ] Fluxo completo testado em produção com um Pix real de valor baixo

## Estado do projeto

Pronto e testado: fluxo do cliente, Pix/PagBank com webhook assinado,
painel do profissional, documentos legais com aceite versionado, API da
landing e deployment em Docker (48 testes automatizados). Depende do
Marcone/PagBank: itens do checklist acima — nenhum deles é defeito de
código, mas todos travam o lançamento para clientes reais.

Desenvolvido pela Primeira Classe Desenvolvimento de Sistemas.
