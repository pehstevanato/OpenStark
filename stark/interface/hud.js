// HUD do modo overlay: lê o estado do Stark e mostra por cima da tela.
const $ = (id) => document.getElementById(id);
const api = (caminho) => fetch(caminho).then((r) => (r.ok ? r.json() : Promise.reject(r)));
const ROTULOS = { parado: 'EM ESPERA', ouvindo: 'ESCUTANDO', pensando: 'PROCESSANDO', falando: 'FALANDO' };
const DIAS = ['DOM', 'SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SÁB'];
const MESES = ['JAN', 'FEV', 'MAR', 'ABR', 'MAI', 'JUN', 'JUL', 'AGO', 'SET', 'OUT', 'NOV', 'DEZ'];
const BLOCOS_ENERGIA = 16;

const HOLO = { parado: 'idle', ouvindo: 'listening', pensando: 'thinking', falando: 'speaking' };
let modo = 'parado';
let versaoConversa = -1;
let ultimaFala = 0;
let versao = 'stark';

function aplicarVersao(nova, nome) {
  document.querySelectorAll('.nome-versao').forEach((el) => { el.textContent = nome.toUpperCase(); });
  $('msg').placeholder = `Digite ou diga “Hey ${nome}”…`;
  if (nova === versao) return;
  versao = nova;
  document.documentElement.dataset.versao = versao;
  $('holo').src = `holograma/index.html?versao=${versao}`;
}

function relogio() {
  const d = new Date();
  $('hora').textContent = d.toTimeString().slice(0, 5);
  $('seg').textContent = String(d.getSeconds()).padStart(2, '0');
  $('data').textContent = `${DIAS[d.getDay()]} · ${String(d.getDate()).padStart(2, '0')} ${MESES[d.getMonth()]} ${d.getFullYear()}`;
  // a régua anda com os segundos (uma volta por minuto)
  $('fita').style.transform = `translateX(${-(d.getSeconds() * 10) % 600}px)`;
  if (Date.now() - ultimaFala > 15000) $('legenda').classList.add('some');
}

async function estado() {
  try {
    const e = await api('/estado');
    aplicarVersao(e.versao, e.nome);
    modo = e.mudo ? 'parado' : e.modo;
    document.body.dataset.modo = modo;
    document.body.classList.toggle('mudo', e.mudo);
    $('btn-mudo').setAttribute('aria-pressed', String(e.mudo));
    $('btn-mudo').textContent = e.mudo ? 'MUDO' : 'MIC';
    $('btn-som').setAttribute('aria-pressed', String(!e.som));
    $('btn-parar').hidden = e.modo !== 'falando';
    $('estado').querySelector('span').textContent = e.mudo ? 'MICROFONE MUDO' : ROTULOS[e.modo] || e.modo.toUpperCase();
    $('h-estado').textContent = e.mudo ? 'MUDO' : ROTULOS[e.modo] || '';
    // o holograma pega o estado por mensagem (como na janela principal)
    $('holo').contentWindow?.postMessage({ state: HOLO[modo] || 'idle' }, location.origin);
    $('s-latencia').textContent = e.latencia ? `${Math.round(e.latencia * 1000)} ms` : '--';
    $('s-modelo').textContent = (e.modelo || '--').split('/').pop().replace(/-instruct$/, '').toUpperCase().slice(0, 22);
    $('s-mic').textContent = e.mudo ? 'MUDO' : e.microfone ? 'ATIVO' : 'DESLIGADO';
    $('s-mic').className = e.mudo ? 'alerta' : e.microfone ? 'ok' : '';
    $('s-nucleo').textContent = 'ONLINE';
    $('s-nucleo').className = 'ok';
    if (e.versao_conversa !== versaoConversa) {
      if (versaoConversa !== -1) legenda();
      versaoConversa = e.versao_conversa;
    }
  } catch {
    $('s-nucleo').textContent = 'SEM SINAL';
    $('s-nucleo').className = 'alerta';
  }
}

async function legenda() {
  try {
    const c = await api('/conversa_recente');
    const voce = [...c.mensagens].reverse().find((m) => m.autor === 'voce');
    const stark = [...c.mensagens].reverse().find((m) => m.autor === 'stark');
    const ultima = c.mensagens[c.mensagens.length - 1];
    $('leg-voce').textContent = voce ? voce.texto : '';
    $('leg-stark').textContent = ultima && ultima.autor === 'stark' && stark ? stark.texto : '';
    $('legenda').classList.remove('some');
    ultimaFala = Date.now();
  } catch { /* sem legenda */ }
}

function medidor(id, pct, texto) {
  const el = $(id);
  el.querySelector('.valor').style.strokeDashoffset = String(314.16 * (1 - Math.min(pct, 100) / 100));
  el.querySelector('b').textContent = texto;
  el.classList.toggle('alto', pct >= 85);
}

function velocidade(kb) {
  return kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB/s` : `${Math.round(kb)} kB/s`;
}

function milhar(n) {
  return n >= 1e6 ? `${(n / 1e6).toFixed(1).replace('.', ',')} mi` : n.toLocaleString('pt-BR');
}

async function telemetria() {
  try {
    const t = await api('/telemetria');
    medidor('m-cpu', t.cpu, `${Math.round(t.cpu)}%`);
    const mem = (t.memoria_usada / t.memoria_total) * 100;
    medidor('m-mem', mem, `${Math.round(mem)}%`);
    if (t.rede) {
      $('r-sobe').textContent = velocidade(t.rede.sobe);
      $('r-desce').textContent = velocidade(t.rede.desce);
    }
    $('l-bateria').hidden = t.bateria_pc == null;
    if (t.bateria_pc != null) $('r-bateria').textContent = `${t.bateria_pc}%`;
    if (t.uso) {
      const u = t.uso;
      $('e-pct').textContent = `${u.bateria}%`;
      const acesos = Math.round((u.bateria / 100) * BLOCOS_ENERGIA);
      [...$('e-pilha').children].forEach((b, i) => b.classList.toggle('on', i < acesos));
      $('e-minuto').textContent = `${u.restantes_minuto}/${u.limite_minuto} POR MIN`;
      $('e-tokens').textContent = `${milhar(u.tokens_hoje)} TOKENS HOJE`;
      document.querySelector('.energia').classList.toggle('baixa', u.bateria <= 25);
    }
  } catch { /* tenta de novo no próximo ciclo */ }
}

async function clima() {
  try {
    const c = await api('/clima');
    $('c-cidade').textContent = c.cidade.toUpperCase();
    $('c-temp').textContent = `${c.temperatura}°`;
    $('c-cond').textContent = c.condicao;
    $('c-dias').innerHTML = c.dias.map((d) => `<div>${d.nome}<b>${d.minima}°/${d.maxima}°</b><span class="chuva">☂ ${d.chuva}%</span></div>`).join('');
  } catch { $('c-cond').textContent = 'indisponível'; }
}

function lista(id, itens, vazio) {
  const ul = $(id);
  ul.innerHTML = '';
  if (!itens.length) { ul.innerHTML = `<li class="vazio">${vazio}</li>`; return; }
  for (const [texto, extra] of itens) {
    const li = document.createElement('li');
    li.textContent = texto;
    const s = document.createElement('small');
    s.textContent = extra;
    li.appendChild(s);
    ul.appendChild(li);
  }
}

async function agenda() {
  try {
    const a = await api('/agenda');
    if (!a.configurada) return lista('agenda', [], 'não configurada');
    if (a.erro) return lista('agenda', [], 'sem acesso agora');
    lista('agenda', a.eventos.slice(0, 3).map((e) => [e.titulo, `${e.dia} ${e.hora}`]), 'nada nos próximos 2 dias');
  } catch { lista('agenda', [], '--'); }
}

async function lembretes() {
  try {
    const l = await api('/lembretes');
    lista('lembretes', l.slice(0, 3).map((r) => [r.texto, `${r.hora} · ${r.falta}`]), 'nenhum');
  } catch { lista('lembretes', [], '--'); }
}

// A janela do HUD é recortada no formato destes elementos: fora deles, o clique vai para o que está atrás.
const SELETOR_PAINEIS = '.barra, .topo, .sistema, .humanoide, .direita .bloco, .medidores, .comando, .estado, .legenda p, body.iniciando .boot';
let ultimoRecorte = '';

function recortar() {
  const retangulos = [];
  for (const el of document.querySelectorAll(SELETOR_PAINEIS)) {
    if (el.closest('.some') || getComputedStyle(el).display === 'none') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || !el.textContent.trim() && !el.matches('.barra, .humanoide')) continue;
    // um pixel de folga em volta para não cortar bordas
    retangulos.push([Math.floor(r.left) - 1, Math.floor(r.top) - 1, Math.ceil(r.width) + 2, Math.ceil(r.height) + 2]);
  }
  const corpo = JSON.stringify({ escala: devicePixelRatio, retangulos });
  if (corpo === ultimoRecorte) return;
  ultimoRecorte = corpo;
  fetch('/hud/recorte', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: corpo }).catch(() => { ultimoRecorte = ''; });
}

async function alternarMudo() {
  const mudo = $('btn-mudo').getAttribute('aria-pressed') !== 'true';
  $('btn-mudo').setAttribute('aria-pressed', String(mudo));
  await fetch('/microfone', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mudo }) }).catch(() => {});
  estado();
}

async function alternarSom() {
  const ligado = $('btn-som').getAttribute('aria-pressed') === 'true';  // pressionado = som desligado
  $('btn-som').setAttribute('aria-pressed', String(!ligado));
  await fetch('/som', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ligado }) }).catch(() => {});
  estado();
}

function pararFala() {
  fetch('/parar', { method: 'POST' }).catch(() => {});
}

async function enviar(evento) {
  evento.preventDefault();
  const texto = $('msg').value.trim();
  if (!texto) return;
  $('msg').value = '';
  $('msg').disabled = $('enviar').disabled = true;
  $('aviso').textContent = 'Processando…';
  try {
    const r = await fetch('/conversar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mensagem: texto }) });
    $('aviso').textContent = r.ok ? '' : 'Não consegui falar com o Stark agora.';
  } catch {
    $('aviso').textContent = 'Não consegui falar com o Stark agora.';
  } finally {
    $('msg').disabled = $('enviar').disabled = false;
    $('msg').focus();
    legenda();
  }
}

function iniciar() {
  $('chat').addEventListener('submit', enviar);
  $('btn-mudo').addEventListener('click', alternarMudo);
  $('btn-som').addEventListener('click', alternarSom);
  $('btn-parar').addEventListener('click', pararFala);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') pararFala(); });
  $('e-pilha').innerHTML = '<i></i>'.repeat(BLOCOS_ENERGIA);
  relogio(); estado(); telemetria(); clima(); agenda(); lembretes(); legenda();
  setInterval(relogio, 1000);
  setInterval(estado, 500);
  setInterval(telemetria, 2000);
  setInterval(lembretes, 30000);
  setInterval(agenda, 5 * 60 * 1000);
  setInterval(clima, 10 * 60 * 1000);
  setTimeout(() => document.body.classList.remove('iniciando'), 2200);
  // confere o formato dos painéis várias vezes por segundo (a legenda e as listas mudam de tamanho)
  setInterval(recortar, 250);
  new ResizeObserver(recortar).observe(document.body);
}

iniciar();
