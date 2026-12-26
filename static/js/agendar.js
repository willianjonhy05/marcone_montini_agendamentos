/* Horários livres na tela de agendamento de um serviço.
   A URL do endpoint vem de data-url-horarios no <form id="form-agendar">. */
(function () {
  'use strict';

  function iniciar() {
    var form = document.getElementById('form-agendar');
    var campo = document.getElementById('id_data_hora_inicio');
    var caixa = document.getElementById('horarios-livres');
    if (!form || !campo || !caixa) return;

    var url = form.getAttribute('data-url-horarios');
    if (!url) return;

    var buscaAtual = 0;

    function limparSelecao() {
      var botoes = caixa.querySelectorAll('button');
      Array.prototype.forEach.call(botoes, function (botao) {
        botao.setAttribute('aria-pressed', 'false');
      });
    }

    function selecionar(botao, data) {
      campo.value = data + 'T' + botao.textContent;
      var botoes = caixa.querySelectorAll('button');
      Array.prototype.forEach.call(botoes, function (outro) {
        outro.setAttribute('aria-pressed', outro === botao ? 'true' : 'false');
      });
    }

    function buscarHorarios() {
      var data = (campo.value || '').slice(0, 10);
      if (!data) {
        caixa.textContent = '';
        return;
      }

      var idBusca = buscaAtual + 1;
      buscaAtual = idBusca;
      caixa.textContent = 'Buscando horários livres.';

      fetch(url + '?data=' + encodeURIComponent(data), {
        headers: { 'Accept': 'application/json' }
      })
        .then(function (resposta) {
          if (!resposta.ok) throw new Error('Falha ao buscar horários');
          return resposta.json();
        })
        .then(function (dados) {
          if (idBusca !== buscaAtual) return;
          caixa.innerHTML = '';
          if (!dados.horarios || !dados.horarios.length) {
            caixa.textContent = 'Sem horários livres nesta data.';
            return;
          }
          dados.horarios.forEach(function (hora) {
            var botao = document.createElement('button');
            botao.type = 'button';
            botao.textContent = hora;
            botao.setAttribute('aria-pressed', 'false');
            botao.addEventListener('click', function () {
              selecionar(botao, data);
            });
            caixa.appendChild(botao);
          });
        })
        .catch(function () {
          if (idBusca !== buscaAtual) return;
          caixa.textContent = 'Não foi possível carregar os horários. Tente novamente.';
        });
    }

    campo.addEventListener('change', buscarHorarios);
    campo.addEventListener('input', limparSelecao);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
