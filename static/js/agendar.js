/* Fluxo linear de agendamento: 1. Data -> 2. Horário disponível.
   O campo Django datetime-local (ex.: id_data_hora_inicio) permanece
   no formulário e recebe exatamente "YYYY-MM-DDTHH:MM" sem pedir a
   escolha do horário duas vezes. Sem JS, o campo nativo continua visível. */
(function () {
  'use strict';

  var DIAS_SEMANA = [
    'Domingo', 'Segunda-feira', 'Terça-feira', 'Quarta-feira',
    'Quinta-feira', 'Sexta-feira', 'Sábado'
  ];

  function dataHojeLocal() {
    var agora = new Date();
    var ano = agora.getFullYear();
    var mes = String(agora.getMonth() + 1).padStart(2, '0');
    var dia = String(agora.getDate()).padStart(2, '0');
    return ano + '-' + mes + '-' + dia;
  }

  function formatarDataPtBr(isoData) {
    var partes = isoData.split('-');
    if (partes.length !== 3) return isoData;
    var ano = parseInt(partes[0], 10);
    var mes = parseInt(partes[1], 10);
    var dia = parseInt(partes[2], 10);
    var dt = new Date(ano, mes - 1, dia);
    var nomeDia = isNaN(dt.getTime()) ? '' : DIAS_SEMANA[dt.getDay()] + ', ';
    return nomeDia + partes[2] + '/' + partes[1] + '/' + partes[0];
  }

  function agruparPorPeriodo(horarios) {
    var grupos = [
      { id: 'manha', titulo: 'Manhã', itens: [] },
      { id: 'tarde', titulo: 'Tarde', itens: [] },
      { id: 'noite', titulo: 'Noite', itens: [] }
    ];
    horarios.forEach(function (hora) {
      var h = parseInt((hora || '0').split(':')[0], 10);
      if (h < 12) grupos[0].itens.push(hora);
      else if (h < 18) grupos[1].itens.push(hora);
      else grupos[2].itens.push(hora);
    });
    return grupos.filter(function (g) { return g.itens.length > 0; });
  }

  function iniciar() {
    var form = document.getElementById('form-agendar');
    if (!form) return;

    var campoId = form.getAttribute('data-campo-id') || 'id_data_hora_inicio';
    var campo = document.getElementById(campoId);
    var url = form.getAttribute('data-url-horarios');
    var seletorData = document.getElementById('seletor-data');
    var blocoNativo = document.getElementById('bloco-datetime-nativo');
    var blocoSeletor = document.getElementById('bloco-seletor-linear');
    var caixa = document.getElementById('horarios-livres');
    var resumo = document.getElementById('resumo-horario');
    var resumoTexto = document.getElementById('resumo-horario-texto');
    var erroInline = document.getElementById('erro-horario');
    var badgeData = document.getElementById('badge-passo-data');
    var badgeHora = document.getElementById('badge-passo-hora');
    var botaoSubmit = form.querySelector('button[type="submit"]');

    if (!campo || !url || !seletorData || !caixa || !blocoSeletor) return;

    /* Ativa o fluxo linear (JS): oculta o datetime-local nativo e remove required
       para impedir validação invisível ou pedido duplo de horário. */
    var valorInicial = campo.value || '';
    if (blocoNativo) blocoNativo.hidden = true;
    campo.type = 'hidden';
    campo.removeAttribute('required');
    blocoSeletor.hidden = false;

    seletorData.min = dataHojeLocal();

    var buscaAtual = 0;
    var dataSelecionada = '';
    var horaSelecionada = '';

    function limparErro() {
      if (erroInline) {
        erroInline.hidden = true;
        erroInline.textContent = '';
      }
    }

    function mostrarErro(mensagem, alvoFoco) {
      if (erroInline) {
        erroInline.textContent = mensagem;
        erroInline.hidden = false;
      }
      if (alvoFoco && typeof alvoFoco.focus === 'function') {
        alvoFoco.focus();
      }
    }

    function atualizarBadges() {
      if (badgeData) badgeData.classList.toggle('concluido', Boolean(dataSelecionada));
      if (badgeHora) badgeHora.classList.toggle('concluido', Boolean(horaSelecionada));
    }

    function atualizarResumo() {
      if (dataSelecionada && horaSelecionada) {
        if (resumoTexto) {
          resumoTexto.textContent = formatarDataPtBr(dataSelecionada) + ' às ' + horaSelecionada;
        }
        if (resumo) resumo.hidden = false;
        if (botaoSubmit) botaoSubmit.removeAttribute('aria-disabled');
      } else {
        if (resumo) resumo.hidden = true;
        if (botaoSubmit) botaoSubmit.setAttribute('aria-disabled', 'true');
      }
      atualizarBadges();
    }

    function mostrarDica(texto, isErro) {
      caixa.innerHTML = '';
      var p = document.createElement('p');
      p.className = isErro ? 'horarios-dica erro' : 'horarios-dica';
      p.textContent = texto;
      caixa.appendChild(p);
    }

    function selecionarHora(botao, data, hora) {
      horaSelecionada = hora;
      campo.value = data + 'T' + hora;
      var botoes = caixa.querySelectorAll('button[data-hora]');
      Array.prototype.forEach.call(botoes, function (outro) {
        outro.setAttribute('aria-pressed', outro === botao ? 'true' : 'false');
      });
      limparErro();
      atualizarResumo();
    }

    function renderizarHorarios(data, horarios, preselecionar) {
      caixa.innerHTML = '';
      if (!horarios || !horarios.length) {
        mostrarDica('Nenhum horário livre nesta data. Experimente escolher outro dia.', false);
        return;
      }

      var grupos = agruparPorPeriodo(horarios);
      var botaoPre = null;

      grupos.forEach(function (grupo) {
        var secao = document.createElement('div');
        secao.className = 'horarios-periodo';

        var titulo = document.createElement('p');
        titulo.className = 'horarios-periodo-titulo';
        titulo.textContent = grupo.titulo;
        secao.appendChild(titulo);

        var grade = document.createElement('div');
        grade.className = 'horarios';
        grade.setAttribute('role', 'group');
        grade.setAttribute('aria-label', 'Horários disponíveis — ' + grupo.titulo);

        grupo.itens.forEach(function (hora) {
          var botao = document.createElement('button');
          botao.type = 'button';
          botao.textContent = hora;
          botao.setAttribute('data-hora', hora);
          botao.setAttribute('aria-pressed', 'false');
          botao.addEventListener('click', function () {
            selecionarHora(botao, data, hora);
          });
          if (preselecionar && preselecionar === hora) {
            botaoPre = botao;
          }
          grade.appendChild(botao);
        });

        secao.appendChild(grade);
        caixa.appendChild(secao);
      });

      if (botaoPre) {
        selecionarHora(botaoPre, data, preselecionar);
      }
    }

    function buscarHorarios(data, horaPreselecionada) {
      dataSelecionada = data || '';
      horaSelecionada = '';
      campo.value = '';
      limparErro();
      atualizarResumo();

      if (!dataSelecionada) {
        mostrarDica('Selecione uma data acima para ver os horários livres.', false);
        return;
      }

      var idBusca = buscaAtual + 1;
      buscaAtual = idBusca;
      mostrarDica('Buscando horários disponíveis…', false);

      fetch(url + '?data=' + encodeURIComponent(dataSelecionada), {
        headers: { 'Accept': 'application/json' }
      })
        .then(function (resposta) {
          if (!resposta.ok) throw new Error('Falha ao buscar horários');
          return resposta.json();
        })
        .then(function (dados) {
          if (idBusca !== buscaAtual) return;
          renderizarHorarios(dataSelecionada, dados.horarios || [], horaPreselecionada);
        })
        .catch(function () {
          if (idBusca !== buscaAtual) return;
          mostrarDica('Não foi possível carregar os horários agora. Tente novamente.', true);
        });
    }

    seletorData.addEventListener('change', function () {
      buscarHorarios(seletorData.value, '');
    });

    form.addEventListener('submit', function (evento) {
      if (!campo.value) {
        evento.preventDefault();
        if (!dataSelecionada) {
          mostrarErro('Escolha uma data para ver os horários disponíveis.', seletorData);
        } else {
          var primeiroBotao = caixa.querySelector('button[data-hora]');
          mostrarErro('Selecione um dos horários disponíveis antes de continuar.', primeiroBotao);
        }
      }
    });

    /* Restaura seleção prévia (ex.: retorno de validação do servidor). */
    if (valorInicial && valorInicial.length >= 10) {
      var dataIni = valorInicial.slice(0, 10);
      var horaIni = valorInicial.length >= 16 ? valorInicial.slice(11, 16) : '';
      seletorData.value = dataIni;
      buscarHorarios(dataIni, horaIni);
    } else {
      atualizarResumo();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
