/* Cadastro: a primeira tela do Idris, antes do Big Bang.
   Analogia: antes de o céu nascer, o Idris pergunta quem você é. O nome que você escolhe é o que
   as estrelas vão escrever na abertura.
   Por enquanto tudo fica guardado só neste aparelho (localStorage), nada vai para servidor.
   O briefing que aparece depois ainda é o do dia, igual para todos; o pedido livre fica salvo para
   quando o briefing sob medida existir. */
(function () {
  var KEY = 'idris.perfil.v1';
  var load = function () { try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { return null; } };
  var save = function (p) { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) {} };
  var profile = load();
  // the name the stars write: letters only, no accents, at most 12
  var starName = function (s) { return String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase().replace(/[^A-Z ]/g, '').replace(/\s+/g, ' ').trim().slice(0, 12).trim(); };
  window.__bxStarName = starName;
  window.__bxProfile = profile;
  window.__bxEditProfile = function () { show(load() || {}, true); };

  var DAYS = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'];
  var TONES = { leve: 'Conversa de café: claro, leve, com um pouco de humor.', serio: 'Direto ao ponto, sóbrio, como um relatório bem escrito.' };
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };

  function show(p, editing) {
    var old = document.getElementById('bx-cad'); if (old) old.remove();
    document.documentElement.classList.add('bx-intro-on');
    var days = Array.isArray(p.dias) ? p.dias.slice() : [0, 1, 2, 3, 4], tone = p.tom || 'leve';
    var root = document.createElement('div');
    root.id = 'bx-cad'; root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-label', 'Cadastro do Idris');
    root.innerHTML =
      '<canvas aria-hidden="true"></canvas>' +
      '<div class="cad-top"><span><svg viewBox="0 0 512 512" aria-hidden="true"><g stroke="#8052ff" stroke-width="22" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M146 300 L214 196 L300 236 L366 150 M214 196 L256 340 L300 236 M256 340 L366 330 L366 150"/></g><g fill="#fff"><circle cx="146" cy="300" r="30"/><circle cx="214" cy="196" r="32"/><circle cx="256" cy="340" r="28"/><circle cx="366" cy="330" r="28"/></g><circle cx="300" cy="236" r="42" fill="#ffb829"/><circle cx="366" cy="150" r="32" fill="#15846e"/></svg>Idris</span>' +
      '<div class="cad-steps" aria-hidden="true"><b></b><i></i><b></b><i></i><b></b><i></i><b></b></div></div>' +
      '<form novalidate autocomplete="on">' +
      // 1. who you are
      '<section class="cad-step" data-step="0">' +
        '<p class="cad-kicker">1 de 4 · Quem é você</p>' +
        '<h2>Antes de o seu céu nascer, me diga quem você é.</h2>' +
        '<label for="cad-nome">Nome completo<input type="text" id="cad-nome" name="name" autocomplete="name" maxlength="80" placeholder="Seu nome e sobrenome"></label>' +
        '<label for="cad-chamado">Como você quer ser chamado?<small>As estrelas vão escrever esse nome na abertura.</small><input type="text" id="cad-chamado" name="nickname" autocomplete="nickname" maxlength="24" placeholder="Ex.: Ana, Dr. Paulo, Gui"></label>' +
      '</section>' +
      // 2. what you want
      '<section class="cad-step" data-step="1">' +
        '<p class="cad-kicker">2 de 4 · Seu briefing</p>' +
        '<h2>O que você quer no seu briefing?</h2>' +
        '<p class="cad-lede">Escreva do seu jeito. Pode ser um assunto, um mercado, um país, um time, uma pergunta que você acompanha ou um dossiê diário. Você decide o que importa.</p>' +
        '<textarea id="cad-quer" aria-label="O que você quer no seu briefing" maxlength="1500" placeholder="Ex.: um dossiê diário de geopolítica financeira, com um mapa de forças mostrando quem influencia quem e como os choques lá fora mexem no Brasil. E uma leitura do dia no final."></textarea>' +
        '<div class="cad-count"><span id="cad-n">0</span> / 1500</div>' +
        '<p class="cad-note">É um briefing: cabe o essencial do dia, em poucos minutos de leitura ou escuta. Pedidos muito longos ou técnicos viram um resumo.</p>' +
      '</section>' +
      // 3. how Idris talks
      '<section class="cad-step" data-step="2">' +
        '<p class="cad-kicker">3 de 4 · Do seu jeito</p>' +
        '<h2>Como o Idris fala com você?</h2>' +
        '<label>Tom</label><div class="cad-pills cad-tone" role="group" aria-label="Tom"><button type="button" data-tom="leve">Leve</button><button type="button" data-tom="serio">Sério</button></div>' +
        '<div class="cad-tone"><p id="cad-tom-d"></p></div>' +
        '<label for="cad-cidade">Sua cidade<small>Para o clima do dia.</small><input type="text" id="cad-cidade" name="city" autocomplete="address-level2" maxlength="60" placeholder="Ex.: Guarulhos, SP"></label>' +
      '</section>' +
      // 4. when
      '<section class="cad-step" data-step="3">' +
        '<p class="cad-kicker">4 de 4 · Quando</p>' +
        '<h2>Quando você quer receber o briefing?</h2>' +
        '<label for="cad-hora">Horário<input type="time" id="cad-hora" step="300"></label>' +
        '<label>Dias</label><div class="cad-pills days" role="group" aria-label="Dias">' + DAYS.map(function (d, i) { return '<button type="button" data-dia="' + i + '">' + d + '</button>'; }).join('') + '</div>' +
        '<dl class="cad-sum" id="cad-sum"></dl>' +
        '<p class="cad-note">Por enquanto o Idris entrega o briefing do dia, igual para todos. O que você escreveu fica guardado só neste aparelho e será usado quando o briefing sob medida estiver pronto.</p>' +
      '</section>' +
      '<p class="cad-err" id="cad-err" role="alert"></p>' +
      '<div class="cad-acts"><button type="button" class="cad-back" id="cad-back">Voltar</button><button type="submit" class="cad-go" id="cad-next"><i aria-hidden="true"></i><span>Continuar</span></button></div>' +
      '</form><div class="cad-point" aria-hidden="true"></div>';
    document.body.appendChild(root);

    var $ = function (s) { return root.querySelector(s); };
    var form = $('form'), steps = root.querySelectorAll('.cad-step'), err = $('#cad-err'), nextBtn = $('#cad-next'), backBtn = $('#cad-back');
    var f = { nome: $('#cad-nome'), chamado: $('#cad-chamado'), quer: $('#cad-quer'), cidade: $('#cad-cidade'), hora: $('#cad-hora') };
    f.nome.value = p.nome || ''; f.chamado.value = p.chamado || ''; f.quer.value = p.quer || ''; f.cidade.value = p.cidade || ''; f.hora.value = p.hora || '06:00';
    var count = function () { $('#cad-n').textContent = f.quer.value.length; };
    f.quer.addEventListener('input', count); count();
    // suggest the first name as the nickname, until the person types their own
    var typedNick = !!p.chamado;
    f.chamado.addEventListener('input', function () { typedNick = true; });
    f.nome.addEventListener('input', function () { if (!typedNick) f.chamado.value = f.nome.value.trim().split(/\s+/)[0] || ''; });

    var paintTone = function () { root.querySelectorAll('[data-tom]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.tom === tone)); }); $('#cad-tom-d').textContent = TONES[tone]; };
    var paintDays = function () { root.querySelectorAll('[data-dia]').forEach(function (b) { b.setAttribute('aria-pressed', String(days.indexOf(+b.dataset.dia) >= 0)); }); };
    root.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      if (b.dataset.tom) { tone = b.dataset.tom; paintTone(); }
      if (b.dataset.dia != null) { var d = +b.dataset.dia, k = days.indexOf(d); if (k >= 0) days.splice(k, 1); else days.push(d); days.sort(); paintDays(); }
    });
    paintTone(); paintDays();

    var cur = 0;
    var summary = function () {
      var rows = [['Nome', f.nome.value.trim()], ['Chamado', f.chamado.value.trim()], ['Quer', f.quer.value.trim()], ['Tom', tone === 'leve' ? 'Leve' : 'Sério'], ['Cidade', f.cidade.value.trim() || '—']];
      $('#cad-sum').innerHTML = rows.map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + esc(r[1]) + '</dd>'; }).join('');
    };
    var go = function (n) {
      cur = n; err.textContent = '';
      steps.forEach(function (s, i) { s.classList.toggle('is-on', i === n); });
      root.querySelectorAll('.cad-steps b').forEach(function (b, i) { b.classList.toggle('on', i <= n); b.classList.toggle('now', i === n); });
      root.querySelectorAll('.cad-steps i').forEach(function (l, i) { l.classList.toggle('on', i < n); });
      backBtn.style.display = n ? '' : 'none';
      nextBtn.querySelector('span').textContent = n < 3 ? 'Continuar' : (editing ? 'Salvar' : 'Criar meu céu');
      if (n === 3) summary();
      root.scrollTop = 0;
      var first = steps[n].querySelector('input, textarea'); if (first && window.innerWidth >= 760) setTimeout(function () { first.focus(); }, 250);
    };
    var check = function () {
      if (cur === 0) {
        if (f.nome.value.trim().split(/\s+/).length < 2) return 'Escreva o nome completo, com sobrenome.';
        if (!starName(f.chamado.value)) return 'Escreva como você quer ser chamado (com letras).';
      }
      if (cur === 1 && f.quer.value.trim().length < 10) return 'Conte, em pelo menos uma frase, o que você quer no briefing.';
      if (cur === 3) {
        if (!/^\d{2}:\d{2}$/.test(f.hora.value)) return 'Escolha um horário.';
        if (!days.length) return 'Escolha pelo menos um dia.';
      }
      return '';
    };
    backBtn.addEventListener('click', function () { if (cur) go(cur - 1); });
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var m = check(); if (m) { err.textContent = m; return; }
      if (cur < 3) { go(cur + 1); return; }
      var out = { nome: f.nome.value.trim(), chamado: f.chamado.value.trim(), quer: f.quer.value.trim(), tom: tone, cidade: f.cidade.value.trim(), hora: f.hora.value, dias: days, criadoEm: p.criadoEm || new Date().toISOString(), atualizadoEm: new Date().toISOString() };
      save(out); window.__bxProfile = out;
      if (editing) { location.reload(); return; }
      collapse();
    });
    go(0);

    /* the sky behind the form: a quiet field of twinkling stars, the same as the opening's dust */
    var cv = $('canvas'), ctx = cv.getContext('2d'), stars = [], W, H, dpr, running = true;
    var size = function () { dpr = Math.min(window.devicePixelRatio || 1, 2); W = innerWidth; H = innerHeight; cv.width = W * dpr; cv.height = H * dpr; };
    size(); addEventListener('resize', size);
    for (var i = 0; i < (W < 760 ? 160 : 280); i++) stars.push({ x: Math.random(), y: Math.random(), r: 0.4 + Math.random() * Math.random() * 1.6, ph: Math.random() * 6.28, tw: 0.5 + Math.random() * 2, b: Math.random() < 0.35 });
    var reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var draw = function (t) {
      if (!running) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
      for (var k = 0; k < stars.length; k++) {
        var s = stars[k]; ctx.globalAlpha = reduced ? 0.7 : 0.35 + 0.6 * (0.5 + 0.5 * Math.sin(t / 1000 * s.tw + s.ph));
        ctx.fillStyle = s.b ? '#b9c8ff' : '#e6e2ff'; ctx.fillRect(s.x * W, s.y * H, s.r, s.r);
      }
      requestAnimationFrame(draw);
    };
    requestAnimationFrame(draw);

    /* the end: the form folds into a single point of light; the Big Bang is born from it */
    var collapse = function () {
      root.classList.add('is-collapsing');
      setTimeout(function () {
        running = false; removeEventListener('resize', size); root.remove();
        if (window.__bootIntro) window.__bootIntro();
      }, reduced ? 50 : 1350);
    };
  }

  // first visit: ask before the Big Bang; already registered: the opening starts right away
  if (!(profile && profile.chamado)) show({}, false);
})();
