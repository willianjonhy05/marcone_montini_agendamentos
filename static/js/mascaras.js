/* Máscaras visuais de CPF e Telefone (somente apresentação no cliente).
   A higienização (apenas dígitos) e a validação oficial ocorrem no back-end. */
(function () {
  'use strict';

  function apenasDigitos(valor) {
    return String(valor || '').replace(/\D/g, '');
  }

  function formatarCPF(valor) {
    var digitos = apenasDigitos(valor).slice(0, 11);
    if (digitos.length <= 3) return digitos;
    if (digitos.length <= 6) {
      return digitos.slice(0, 3) + '.' + digitos.slice(3);
    }
    if (digitos.length <= 9) {
      return digitos.slice(0, 3) + '.' + digitos.slice(3, 6) + '.' + digitos.slice(6);
    }
    return (
      digitos.slice(0, 3) + '.' +
      digitos.slice(3, 6) + '.' +
      digitos.slice(6, 9) + '-' +
      digitos.slice(9)
    );
  }

  function normalizarDigitosTelefone(valor) {
    var digitos = apenasDigitos(valor);
    /* Ao colar "+55 (86) 99999-9999", remove o DDI 55 automaticamente. */
    if ((digitos.length === 12 || digitos.length === 13) && digitos.indexOf('55') === 0) {
      digitos = digitos.slice(2);
    }
    return digitos.slice(0, 11);
  }

  function formatarTelefone(valor) {
    var digitos = normalizarDigitosTelefone(valor);
    if (!digitos) return '';
    if (digitos.length <= 2) {
      return '(' + digitos;
    }
    if (digitos.length <= 6) {
      return '(' + digitos.slice(0, 2) + ') ' + digitos.slice(2);
    }
    if (digitos.length <= 10) {
      /* Fixo: (XX) XXXX-XXXX */
      return (
        '(' + digitos.slice(0, 2) + ') ' +
        digitos.slice(2, 6) + '-' +
        digitos.slice(6)
      );
    }
    /* Celular: (XX) XXXXX-XXXX */
    return (
      '(' + digitos.slice(0, 2) + ') ' +
      digitos.slice(2, 7) + '-' +
      digitos.slice(7)
    );
  }

  function posicaoCursorPorDigitos(textoFormatado, qtdDigitosAntes) {
    if (qtdDigitosAntes <= 0) return 0;
    var vistos = 0;
    for (var i = 0; i < textoFormatado.length; i++) {
      if (/\d/.test(textoFormatado.charAt(i))) {
        vistos++;
        if (vistos === qtdDigitosAntes) return i + 1;
      }
    }
    return textoFormatado.length;
  }

  function aplicarMascara(input, formatador) {
    var inicio = input.selectionStart;
    var valorAtual = input.value;
    var digitosAntes = (inicio !== null && inicio !== undefined)
      ? apenasDigitos(valorAtual.slice(0, inicio)).length
      : null;

    var formatado = formatador(valorAtual);
    if (valorAtual !== formatado) {
      input.value = formatado;
      if (digitosAntes !== null && document.activeElement === input && typeof input.setSelectionRange === 'function') {
        var novaPos = posicaoCursorPorDigitos(formatado, digitosAntes);
        input.setSelectionRange(novaPos, novaPos);
      }
    }
  }

  function conectarCampo(input, formatador) {
    if (!input) return;

    /* Formata valor inicial (ex.: retorno do servidor após erro de validação). */
    if (input.value) {
      input.value = formatador(input.value);
    }

    input.addEventListener('input', function () {
      aplicarMascara(input, formatador);
    });

    input.addEventListener('paste', function (evento) {
      var clipboard = evento.clipboardData || window.clipboardData;
      if (!clipboard) return;
      var textoColado = clipboard.getData('text');
      if (!textoColado) return;
      evento.preventDefault();
      var formatado = formatador(textoColado);
      input.value = formatado;
      if (typeof input.setSelectionRange === 'function') {
        input.setSelectionRange(formatado.length, formatado.length);
      }
      input.dispatchEvent(new Event('change', { bubbles: true }));
    });
  }

  function iniciar() {
    var cpfs = document.querySelectorAll('input[data-mascara="cpf"]');
    Array.prototype.forEach.call(cpfs, function (campo) {
      conectarCampo(campo, formatarCPF);
    });

    var telefones = document.querySelectorAll('input[data-mascara="telefone"]');
    Array.prototype.forEach.call(telefones, function (campo) {
      conectarCampo(campo, formatarTelefone);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
