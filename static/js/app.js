(function () {
  'use strict';

  var raiz = document.documentElement;
  raiz.classList.add('js');

  /* ============================================================
     Menu principal (público e cliente) — drawer mobile limpo
     ============================================================ */
  function iniciarMenuPublico() {
    var topo = document.querySelector('.topo');
    var botao = document.querySelector('.nav-toggle');
    var nav = document.getElementById('menu-principal');
    var overlay = document.querySelector('.nav-overlay');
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
      if (overlay) overlay.hidden = desktop.matches ? true : !aberto;
      document.body.classList.toggle('menu-travado', !desktop.matches && aberto);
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

    if (overlay) {
      overlay.addEventListener('click', function () {
        aplicarEstado(false);
        botao.focus();
      });
    }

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

    if (typeof desktop.addEventListener === 'function') {
      desktop.addEventListener('change', ajustarLayout);
    } else if (typeof desktop.addListener === 'function') {
      desktop.addListener(ajustarLayout);
    }

    ajustarLayout();
  }

  /* ============================================================
     Menu lateral do painel do profissional (drawer mobile)
     ============================================================ */
  function iniciarMenuPainel() {
    var shell = document.querySelector('.painel-shell');
    var botaoAbrir = document.querySelector('[data-painel-abrir]');
    var botaoFechar = document.querySelector('[data-painel-fechar]');
    var sidebar = document.getElementById('painel-sidebar');
    var overlay = document.querySelector('.painel-overlay');
    if (!shell || !botaoAbrir || !sidebar) return;

    var desktop = window.matchMedia('(min-width: 1024px)');
    var principal = shell.querySelector('.painel-principal');
    var bottomNav = shell.querySelector('.painel-bottom-nav');

    function estaAberto() {
      return shell.classList.contains('sidebar-aberta');
    }

    function aplicarEstado(aberto) {
      shell.classList.toggle('sidebar-aberta', aberto);
      botaoAbrir.setAttribute('aria-expanded', aberto ? 'true' : 'false');
      if (overlay) overlay.hidden = desktop.matches ? true : !aberto;
      document.body.classList.toggle('menu-travado', !desktop.matches && aberto);
      var drawerAtivo = !desktop.matches && aberto;
      if (principal) principal.inert = drawerAtivo;
      if (bottomNav) bottomNav.inert = drawerAtivo;
      if (desktop.matches) {
        sidebar.removeAttribute('aria-hidden');
        sidebar.removeAttribute('role');
        sidebar.removeAttribute('aria-modal');
      } else {
        sidebar.setAttribute('aria-hidden', aberto ? 'false' : 'true');
        sidebar.setAttribute('role', 'dialog');
        if (aberto) sidebar.setAttribute('aria-modal', 'true');
        else sidebar.removeAttribute('aria-modal');
      }
    }

    function ajustarLayout() {
      aplicarEstado(false);
    }

    botaoAbrir.addEventListener('click', function () {
      aplicarEstado(!estaAberto());
      if (estaAberto() && botaoFechar) botaoFechar.focus();
    });

    if (botaoFechar) {
      botaoFechar.addEventListener('click', function () {
        aplicarEstado(false);
        botaoAbrir.focus();
      });
    }

    if (overlay) {
      overlay.addEventListener('click', function () {
        aplicarEstado(false);
        botaoAbrir.focus();
      });
    }

    sidebar.addEventListener('click', function (evento) {
      var alvo = evento.target.closest('a');
      if (alvo && !desktop.matches) aplicarEstado(false);
    });

    document.addEventListener('keydown', function (evento) {
      if (evento.key === 'Escape' && estaAberto() && !desktop.matches) {
        aplicarEstado(false);
        botaoAbrir.focus();
      }
    });

    if (typeof desktop.addEventListener === 'function') {
      desktop.addEventListener('change', ajustarLayout);
    } else if (typeof desktop.addListener === 'function') {
      desktop.addListener(ajustarLayout);
    }

    ajustarLayout();
  }

  /* ============================================================
     Destaque acessível da página atual (navbar, sidebar e bottom nav)
     ============================================================ */
  function marcarPaginaAtual() {
    var caminho = (window.location.pathname || '/').replace(/\/+$/, '') || '/';
    var grupos = document.querySelectorAll('.nav, .painel-menu, .painel-bottom-nav');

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

        /* "/painel" só acende na página exata de início do painel. */
        if ((grupo.classList.contains('painel-menu') || grupo.classList.contains('painel-bottom-nav')) && destino === '/painel') {
          corresponde = caminho === destino;
        }

        /* "/painel/agenda" não deve acender junto com "/painel/agenda/semana". */
        if (destino === '/painel/agenda' && caminho.indexOf('/painel/agenda/semana') === 0) {
          corresponde = false;
        }

        if (corresponde && destino.length > melhorTamanho) {
          melhor = link;
          melhorTamanho = destino.length;
        }
      });

      if (melhor) melhor.setAttribute('aria-current', 'page');
    });
  }

  /* ============================================================
     Clique nos chips de horário livre na tela de reagendamento do painel
     ============================================================ */
  function iniciarReagendarPainel() {
    var grupo = document.querySelector('[data-reagendar-chips]');
    var inputData = document.getElementById('id_data');
    var inputHora = document.getElementById('id_hora');
    if (!grupo || !inputData || !inputHora) return;

    var dataSlot = grupo.getAttribute('data-data');
    var botoes = grupo.querySelectorAll('button[data-hora]');

    Array.prototype.forEach.call(botoes, function (botao) {
      botao.addEventListener('click', function () {
        var hora = botao.getAttribute('data-hora');
        if (dataSlot) inputData.value = dataSlot;
        inputHora.value = hora;
        Array.prototype.forEach.call(botoes, function (outro) {
          outro.setAttribute('aria-pressed', outro === botao ? 'true' : 'false');
        });
      });
    });
  }

  function iniciar() {
    iniciarMenuPublico();
    iniciarMenuPainel();
    marcarPaginaAtual();
    iniciarReagendarPainel();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
