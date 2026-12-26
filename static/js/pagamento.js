/* Tela de pagamento Pix: cronômetro regressivo, copiar código e
   consulta do status. URLs e horário de expiração chegam por data-* no
   elemento #pagamento-pix (renderizados pelo template). */
(function () {
  'use strict';

  function iniciar() {
    var raiz = document.getElementById('pagamento-pix');
    if (!raiz) return;

    var contagem = document.getElementById('contagem');
    var status = document.getElementById('status-pix');
    var copiar = document.getElementById('copiar');
    var campo = document.getElementById('copia-cola');
    var urlStatus = raiz.getAttribute('data-status-url');
    var urlConfirmacao = raiz.getAttribute('data-confirmacao-url');

    var textoExpirado = 'O prazo desta reserva acabou. Volte e escolha o horário novamente.';
    var textoExpiradoPagou = 'O prazo desta reserva acabou. Se você já pagou, aguarde a confirmação ou fale pelo WhatsApp.';

    var valorExpiracao = raiz.getAttribute('data-expira-em');
    var expiraEm = valorExpiracao ? new Date(valorExpiracao).getTime() : NaN;
    var prazoAvisado = false;
    var intervalo = null;

    function tick() {
      if (!isFinite(expiraEm)) return;
      var resta = Math.max(0, expiraEm - Date.now());
      if (contagem) {
        var minutos = Math.floor(resta / 60000);
        var segundos = Math.floor((resta % 60000) / 1000);
        contagem.textContent = minutos + ':' + String(segundos).padStart(2, '0');
      }
      if (resta <= 0) {
        if (!prazoAvisado) {
          prazoAvisado = true;
          if (contagem) contagem.classList.add('expirado');
          if (status) status.textContent = textoExpirado;
        }
        if (intervalo) {
          clearInterval(intervalo);
          intervalo = null;
        }
      }
    }

    if (isFinite(expiraEm)) {
      tick();
      intervalo = setInterval(tick, 1000);
    }

    if (copiar && campo) {
      var rotuloOriginal = copiar.textContent;
      var tempoRotulo = null;
      function marcarCopiado() {
        copiar.textContent = 'Copiado';
        if (tempoRotulo) clearTimeout(tempoRotulo);
        tempoRotulo = setTimeout(function () {
          copiar.textContent = rotuloOriginal;
        }, 2500);
      }
      copiar.addEventListener('click', function () {
        campo.focus();
        campo.select();
        try {
          campo.setSelectionRange(0, campo.value.length);
        } catch (erro) {}
        if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
          navigator.clipboard.writeText(campo.value).then(marcarCopiado, function () {
            try {
              if (document.execCommand('copy')) marcarCopiado();
            } catch (erro) {}
          });
        } else {
          try {
            if (document.execCommand('copy')) marcarCopiado();
          } catch (erro) {}
        }
      });
    }

    if (!urlStatus || !urlConfirmacao) return;

    function consultar() {
      fetch(urlStatus, { headers: { 'Accept': 'application/json' } })
        .then(function (resposta) {
          if (!resposta.ok) throw new Error('Falha ao consultar pagamento');
          return resposta.json();
        })
        .then(function (dados) {
          if (dados.status === 'PAGO_PARCIAL' || dados.status === 'CONCLUIDO' || dados.status === 'PAGAMENTO_TARDIO') {
            window.location.href = urlConfirmacao;
          } else if (dados.expirado) {
            if (status) status.textContent = textoExpiradoPagou;
          } else {
            setTimeout(consultar, 4000);
          }
        })
        .catch(function () {
          setTimeout(consultar, 6000);
        });
    }

    setTimeout(consultar, 4000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
