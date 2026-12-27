(function () {
  'use strict';

  var raiz = document.documentElement;
  raiz.classList.add('js');

  /* Menu principal: hambúrguer no mobile/tablet estreito.
     O HTML continua navegável sem JS (o botão nasce oculto e o
     menu aparece normalmente); o script só ativa o modo recolhido. */
  function iniciarMenu() {
    var topo = document.querySelector('.topo');
    var botao = document.querySelector('.nav-toggle');
    var nav = document.getElementById('menu-principal');
    if (!topo || !botao || !nav) return;

    var desktop = window.matchMedia('(min-width: 861px)');

    function estaAberto() {
      return topo.classList.contains('menu-aberto');
    }

    function aplicarEstado(aberto) {
      topo.classList.toggle('menu-aberto', aberto);
      botao.setAttribute('aria-expanded', aberto ? 'true' : 'false');
      botao.setAttribute('aria-label', aberto ? 'Fechar menu' : 'Abrir menu');
      nav.hidden = desktop.matches ? false : !aberto;
    }

    function ajustarLayout() {
      if (desktop.matches) {
        botao.hidden = true;
        aplicarEstado(false);
      } else {
        botao.hidden = false;
        aplicarEstado(false);
      }
    }

    botao.addEventListener('click', function () {
      aplicarEstado(!estaAberto());
    });

    nav.addEventListener('click', function (evento) {
      var alvo = evento.target.closest('a, button');
      if (alvo && !desktop.matches) aplicarEstado(false);
    });

    document.addEventListener('keydown', function (evento) {
      if (evento.key === 'Escape' && estaAberto()) {
        aplicarEstado(false);
        botao.focus();
      }
    });

    document.addEventListener('click', function (evento) {
      if (estaAberto() && !topo.contains(evento.target)) aplicarEstado(false);
    });

    if (typeof desktop.addEventListener === 'function') {
      desktop.addEventListener('change', ajustarLayout);
    } else if (typeof desktop.addListener === 'function') {
      desktop.addListener(ajustarLayout);
    }

    ajustarLayout();
  }

  /* Destaque acessível do link da página atual (navbar e painel). */
  function marcarPaginaAtual() {
    var caminho = (window.location.pathname || '/').replace(/\/+$/, '') || '/';
    var grupos = document.querySelectorAll('.nav, .painel-nav');

    Array.prototype.forEach.call(grupos, function (grupo) {
      var melhor = null;
      var melhorTamanho = -1;
      var links = grupo.querySelectorAll('a[href]');

      Array.prototype.forEach.call(links, function (link) {
        if (link.target === '_blank' || link.hasAttribute('download')) return;
        var url;
        try {
          url = new URL(link.getAttribute('href'), window.location.href);
        } catch (erro) {
          return;
        }
        if (url.origin !== window.location.origin) return;

        var destino = url.pathname.replace(/\/+$/, '') || '/';
        var corresponde = destino === caminho ||
          (destino.length > 1 && caminho.indexOf(destino + '/') === 0);

        /* "/painel/" só deve acender em si mesmo, não em todas as subpáginas. */
        if (grupo.classList.contains('painel-nav') && destino === '/painel') {
          corresponde = caminho === destino;
        }

        if (corresponde && destino.length > melhorTamanho) {
          melhor = link;
          melhorTamanho = destino.length;
        }
      });

      if (melhor) melhor.setAttribute('aria-current', 'page');
    });
  }

  function iniciar() {
    iniciarMenu();
    marcarPaginaAtual();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
