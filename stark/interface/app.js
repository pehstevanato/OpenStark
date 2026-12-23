// Interface do Stark: busca o estado no servidor local e desenha a tela.
'use strict';

const $ = (id) => document.getElementById(id);
const app = $('app');
const NOMES_MODO = { parado: 'EM ESPERA', ouvindo: 'OUVINDO', pensando: 'PENSANDO', falando: 'FALANDO' };
let versaoConversa = -1;
let enviando = false;

async function api(caminho, opcoes = {}) {
  const resposta = await fetch(caminho, {
    headers: { 'Content-Type': 'application/json' },
    ...opcoes,
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.detail || `Erro ${resposta.status}`);
  return dados;
}

function criar(tag, classe, texto) {
  const el = document.createElement(tag);
  if (classe) el.className = classe;
  if (texto !== undefined) el.textContent = texto;
  return el;
}

// --- núcleo ---------------------------------------------------------------

function montarNucleo() {
  const ns = 'http://www.w3.org/2000/svg';
  const marcas = $('marcas');
  for (let i = 0; i < 72; i++) {
    const linha = document.createElementNS(ns, 'line');
    const grande = i % 6 === 0;
    linha.setAttribute('x1', 130); linha.setAttribute('y1', 4);
    linha.setAttribute('x2', 130); linha.setAttribute('y2', grande ? 16 : 10);
    linha.setAttribute('stroke', grande ? '#E3B85A' : 'rgba(227,184,90,.35)');
    linha.setAttribute('stroke-width', 1.2);
    linha.setAttribute('transform', `rotate(${i * 5} 130 130)`);
    linha.style.animationDelay = `${(i / 72) * 2.4}s`; // ouvindo: as marcações acendem em volta, uma após a outra
    marcas.appendChild(linha);
  }
  const onda = $('onda');
  for (let i = 0; i < 36; i++) {
    const barra = criar('span');
    barra.style.setProperty('--h', `${Math.round(8 + 20 * (1 - Math.abs(i - 17.5) / 18))}px`);
    barra.style.background = i % 2 ? '#B3261E' : '#E3B85A';
    barra.style.animationDelay = `${((i * 37) % 11) / 20}s`;
    onda.appendChild(barra);
  }
}

let mudo = false;
let visual = 'nucleo';
let versao = 'stark';
let nome = 'Stark';

function definirModo(modo) {
  app.className = `app modo-${modo}${mudo ? ' mudo' : ''} visual-${visual}`;
  $('ler-modo').textContent = mudo ? 'MUDO' : (NOMES_MODO[modo] || modo.toUpperCase());
  window.Holograma.definir(modo, mudo);
  window.Cena.definir(modo, mudo);
  window.Energia.definir(modo, mudo);
}

function aplicarVisual(novo) {
  visual = novo === 'holograma' ? 'holograma' : 'nucleo';
  app.classList.remove('visual-nucleo', 'visual-holograma');
  app.classList.add(`visual-${visual}`);
  window.Holograma.ligar(visual === 'holograma');
  window.Cena.ligar(visual === 'nucleo' && versao === 'stark');
  window.Energia.ligar(visual === 'nucleo' && versao !== 'stark');
}

// --- versões ------------------------------------------------------------------

function aplicarVersao(nova, novoNome) {
  if (nova === versao && novoNome === nome) return;
  const mudou = nova !== versao;
  versao = nova;
  nome = novoNome;
  document.documentElement.dataset.versao = versao;
  $('nome-versao').textContent = nome.toUpperCase();
  $('msg').placeholder = `Digite um comando ou diga “Hey ${nome}”…`;
  versaoConversa = -1;  // redesenha a conversa com o nome novo
  if (!mudou) return;
  window.Holograma.versao = versao;
  window.Energia.versao = versao;
  aplicarVisual(visual);
  carregarImagem();
  atualizarTelemetria();
}

async function carregarImagem(dados) {
  const { imagem } = dados || await api('/versoes');
  window.Energia.imagem(imagem ? `/versoes/imagem?v=${versao}-${Date.now()}` : '');
  $('tirar-imagem').hidden = !imagem;
}

async function trocarVersao(id) {
  const dados = await api('/versoes', { method: 'POST', body: JSON.stringify({ versao: id }) });
  const nova = dados.versoes.find((v) => v.id === dados.atual);
  aplicarVersao(nova.id, nova.nome);
  if ($('config').open) await preencherConfig();
  if (!nova.batizada) {
    $('nome-batismo').value = '';
    $('nome-batismo').placeholder = nova.nome;
    $('aviso-batismo').textContent = '';
    $('batismo').showModal();
  }
}

// Escolher pelo nome, em vez de passar por todas: cada troca abre um chat novo e muda a voz.
function fecharMenuDeVersoes() {
  $('menu-versao').hidden = true;
  $('btn-versao').setAttribute('aria-expanded', 'false');
}

async function abrirMenuDeVersoes() {
  const { atual, versoes } = await api('/versoes');
  $('menu-versao').replaceChildren(...versoes.map((opcao) => {
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.setAttribute('role', 'menuitemradio');
    botao.setAttribute('aria-checked', opcao.id === atual);
    botao.textContent = opcao.nome;
    botao.addEventListener('click', async () => {
      fecharMenuDeVersoes();
      try { await trocarVersao(opcao.id); } catch (erro) { avisarNosChats(erro.message); }
    });
    return botao;
  }));
  const canto = $('btn-versao').getBoundingClientRect();
  $('menu-versao').style.top = `${canto.bottom + 6}px`;
  $('menu-versao').style.right = `${innerWidth - canto.right}px`;
  $('menu-versao').hidden = false;
  $('btn-versao').setAttribute('aria-expanded', 'true');
}

async function batizar(novo) {
  await api('/versoes', { method: 'PATCH', body: JSON.stringify({ titulo: novo }) });
  aplicarVersao(versao, novo);
  if ($('config').open) $('form-config').NOME_VERSAO.value = novo;
}

async function guardarImagem(arquivo) {
  const r = await fetch('/versoes/imagem', { method: 'PUT', body: arquivo });
  const dados = await r.json();
  if (!r.ok) throw new Error(dados.detail);
  await carregarImagem(dados);
}

function prepararVersoes() {
  const avisar = (acao) => async () => {
    try { await acao(); } catch (erro) { $('config-aviso').textContent = erro.message; }
  };
  $('btn-versao').addEventListener('click', async () => {
    if (!$('menu-versao').hidden) { fecharMenuDeVersoes(); return; }
    try { await abrirMenuDeVersoes(); } catch (erro) { avisarNosChats(erro.message); }
  });
  document.addEventListener('pointerdown', (e) => { if (!e.target.closest('#menu-versao, #btn-versao')) fecharMenuDeVersoes(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') fecharMenuDeVersoes(); });
  $('voz-padrao').addEventListener('click', avisar(async () => {
    await api('/versoes/voz', { method: 'POST' });
    await preencherConfig();
    $('config-aviso').textContent = 'Voz padrão de volta.';
    atualizarTelemetria();
  }));
  $('por-imagem').addEventListener('click', () => $('arquivo-imagem').click());
  $('arquivo-imagem').addEventListener('change', avisar(async () => {
    const [arquivo] = $('arquivo-imagem').files;
    $('arquivo-imagem').value = '';
    if (arquivo) await guardarImagem(arquivo);
  }));
  $('tirar-imagem').addEventListener('click', avisar(async () => carregarImagem(await api('/versoes/imagem', { method: 'DELETE' }))));
  $('form-batismo').addEventListener('submit', async (e) => {
    e.preventDefault();
    const campo = $('nome-batismo');
    try { await batizar(campo.value.trim() || campo.placeholder); $('batismo').close(); }
    catch (erro) { $('aviso-batismo').textContent = erro.message; }
  });
}

async function alternarVisual() {
  const novo = visual === 'holograma' ? 'nucleo' : 'holograma';
  aplicarVisual(novo);
  api('/configuracoes', { method: 'POST', body: JSON.stringify({ STARK_VISUAL: novo }) }).catch(() => {});
}

function mostrarMudo(microfone) {
  for (const botao of [$('btn-mudo'), $('btn-mudo-entrada')]) {
    botao.disabled = !microfone;
    botao.setAttribute('aria-pressed', String(mudo));
  }
  $('nucleo').disabled = !microfone;
  $('mudo-rotulo').textContent = !microfone ? 'MIC OFF' : mudo ? 'MIC MUDO' : 'MIC ATIVO';
}

function mostrarDica(texto) {
  const dica = $('dica');
  if (!texto) { dica.classList.remove('ativa'); return; }
  dica.replaceChildren(`Ouvi “${texto.length > 60 ? texto.slice(0, 60) + '…' : texto}”. Comece com `, criar('b', '', `“${nome}”`), ' para eu responder.');
  dica.classList.add('ativa');
}

let som = true;

function mostrarSom() {
  $('btn-som').setAttribute('aria-pressed', String(som));
}

async function alternarSom() {
  try {
    const r = await api('/som', { method: 'POST', body: JSON.stringify({ ligado: !som }) });
    som = r.som;
    mostrarSom();
  } catch { /* tenta de novo no próximo clique */ }
}

function pararFala() {
  api('/parar', { method: 'POST' }).catch(() => {});
}

async function alternarMudo() {
  try {
    const r = await api('/microfone', { method: 'POST', body: JSON.stringify({ mudo: !mudo }) });
    mudo = r.mudo;
    atualizarEstado();
  } catch { /* tenta de novo no próximo clique */ }
}

// --- estado e conversa ------------------------------------------------------

async function atualizarEstado() {
  try {
    const e = await api('/estado');
    mudo = e.mudo;
    aplicarVersao(e.versao, e.nome);
    definirModo(enviando && e.modo === 'parado' ? 'pensando' : e.modo);
    mostrarMudo(e.microfone);
    som = e.som;
    mostrarSom();
    $('btn-parar').classList.toggle('visivel', e.modo === 'falando');
    $('ler-mic').textContent = !e.microfone ? 'DESLIGADO' : mudo ? 'MUDO' : 'ATIVO';
    $('ler-mic').style.color = !e.microfone ? '#8E8A84' : mudo ? '#F08A80' : '#7FE0A8';
    $('ler-ferramentas').textContent = `${e.ferramentas} / ${e.ferramentas}`;
    $('ler-latencia').textContent = e.latencia ? `${e.latencia.toFixed(1).replace('.', ',')} s` : '--';
    $('selo-latencia').textContent = `LINK NVIDIA · ${e.latencia ? Math.round(e.latencia * 1000) + ' ms' : '--'}`;
    $('selo-modelo').textContent = e.modelo.split('/').pop().replace(/-/g, ' ').toUpperCase();
    $('selo-nucleo').className = 'selo verde';
    $('selo-nucleo').lastChild.textContent = 'NÚCLEO ONLINE';
    mostrarDica(e.ignorado);
    if (e.versao_conversa !== versaoConversa) await carregarConversa();
  } catch {
    $('selo-nucleo').className = 'selo erro';
    $('selo-nucleo').lastChild.textContent = 'SEM CONEXÃO';
  }
}

function argumentosLegiveis(json) {
  try {
    const valores = Object.values(JSON.parse(json || '{}'));
    return valores.map((v) => (typeof v === 'string' ? `"${v}"` : String(v))).join(', ');
  } catch { return ''; }
}

function desenharMensagem(m) {
  const fragmento = document.createDocumentFragment();
  for (const f of m.ferramentas || []) {
    const linha = criar('div', 'ferramenta');
    linha.append(criar('span', 'seta', '› '), `${f.nome}(`, criar('span', 'arg', argumentosLegiveis(f.argumentos)), ') ');
    linha.append(criar('span', f.ok ? 'ok' : 'falha', f.ok ? '✓' : '✗'), ` ${String(f.duracao).replace('.', ',')} s`);
    fragmento.append(linha);
  }
  const bloco = criar('div', `msg ${m.autor}${m.erro ? ' erro' : ''}`);
  bloco.append(criar('div', 'quem', `${m.autor === 'voce' ? 'VOCÊ' : (m.nome || nome).toUpperCase()} · ${m.hora}`));
  bloco.append(criar('div', 'texto', m.texto));
  fragmento.append(bloco);
  return fragmento;
}

async function carregarConversa() {
  const dados = await api('/historico');
  versaoConversa = dados.versao;
  const conversa = $('conversa');
  conversa.replaceChildren();
  if (!dados.mensagens.length) { const vazio = criar('p', 'vazio mono', `Diga “${nome}” ou digite um comando abaixo.`); vazio.id = 'vazio'; conversa.append(vazio); }
  for (const m of dados.mensagens) conversa.append(desenharMensagem(m));
  if (enviando) conversa.append(criar('div', 'pensando-agora', 'processando '));
  conversa.scrollTop = conversa.scrollHeight;
  carregarChats();
}

// --- chats ---------------------------------------------------------------------

function quandoFoi(iso) {
  const data = new Date(iso);
  const hoje = new Date().toDateString() === data.toDateString();
  return hoje ? data.toTimeString().slice(0, 5) : data.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' });
}

function botaoDeIcone(rotulo, desenho) {
  const botao = criar('button', 'icone');
  botao.type = 'button';
  botao.title = rotulo;
  botao.setAttribute('aria-label', rotulo);
  botao.innerHTML = `<svg viewBox="0 0 24 24"><path d="${desenho}"/></svg>`;
  return botao;
}

async function carregarChats() {
  try {
    const { atual, chats } = await api('/chats');
    $('titulo-chat').textContent = chats.find((c) => c.id === atual)?.titulo || 'Chat novo';
    if ($('lista-chats').querySelector('input')) return;  // não apaga o nome que está sendo digitado
    $('lista-chats').replaceChildren(...chats.map((c) => linhaDoChat(c, c.id === atual)));
    if (!chats.length) $('lista-chats').append(criar('li', 'vazio', 'Nenhum chat guardado ainda.'));
  } catch { /* tenta de novo na próxima mudança */ }
}

function linhaDoChat(chat, aberto) {
  const linha = criar('li', aberto ? 'aberto' : '');
  const abrir = criar('button', 'abrir');
  abrir.type = 'button';
  if (aberto) abrir.setAttribute('aria-current', 'true');
  abrir.append(criar('span', 'nome', chat.titulo), criar('small', 'mono', quandoFoi(chat.quando)));
  abrir.addEventListener('click', () => mudarChats(`/chats/${chat.id}/abrir`, 'POST', true));

  const renomear = botaoDeIcone('Renomear', 'M4 20h4L19 9l-4-4L4 16v4z');
  renomear.addEventListener('click', () => {
    const campo = criar('input');
    campo.value = chat.titulo;
    campo.maxLength = 60;
    campo.setAttribute('aria-label', 'Nome do chat');
    let terminou = false;
    const terminar = (salvar) => {
      if (terminou) return;
      terminou = true;
      const titulo = campo.value.trim();
      campo.remove();
      if (salvar && titulo && titulo !== chat.titulo) mudarChats(`/chats/${chat.id}`, 'PATCH', false, { titulo });
      else carregarChats();
    };
    campo.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') terminar(true);
      if (e.key === 'Escape') { e.stopPropagation(); terminar(false); }
    });
    campo.addEventListener('blur', () => terminar(true));
    linha.replaceChildren(campo);
    campo.select();
  });

  const apagar = botaoDeIcone('Apagar', 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13');
  apagar.addEventListener('click', () => {
    if (apagar.classList.contains('confirmar')) { mudarChats(`/chats/${chat.id}`, 'DELETE'); return; }
    apagar.classList.add('confirmar');  // apagar não tem volta: pede um segundo clique
    apagar.textContent = 'APAGAR?';
    setTimeout(carregarChats, 4000);
  });
  linha.append(abrir, renomear, apagar);
  return linha;
}

async function mudarChats(caminho, metodo, fechar = false, corpo) {
  $('aviso-chats').textContent = '';
  try {
    await api(caminho, { method: metodo, ...(corpo && { body: JSON.stringify(corpo) }) });
    await carregarConversa();
    if (fechar) { mostrarChats(false); $('msg').focus(); }
  } catch (erro) {
    avisarNosChats(erro.message);
  }
}

function avisarNosChats(texto) {
  mostrarChats(true);
  $('aviso-chats').textContent = texto;
  setTimeout(() => { $('aviso-chats').textContent = ''; }, 5000);
}

function mostrarChats(abrir) {
  $('gaveta').hidden = !abrir;
  $('btn-chats').setAttribute('aria-expanded', String(abrir));
  if (abrir) { $('aviso-chats').textContent = ''; carregarChats(); }
}

async function enviar(evento) {
  evento.preventDefault();
  const campo = $('msg');
  const texto = campo.value.trim();
  if (!texto || enviando) return;
  campo.value = '';
  enviando = true;
  definirModo('pensando');
  const conversa = $('conversa');
  $('vazio')?.remove();
  conversa.append(desenharMensagem({ autor: 'voce', texto, hora: new Date().toTimeString().slice(0, 5) }));
  conversa.append(criar('div', 'pensando-agora', 'processando '));
  conversa.scrollTop = conversa.scrollHeight;
  try {
    await api('/conversar', { method: 'POST', body: JSON.stringify({ mensagem: texto }) });
  } catch { /* o erro já vem registrado na conversa */ }
  enviando = false;
  await carregarConversa();
  atualizarEstado();
}

// --- painel lateral -----------------------------------------------------------

async function atualizarClima() {
  try {
    const c = await api('/clima');
    $('clima-cidade').textContent = c.cidade.toUpperCase();
    $('clima-temp').textContent = `${c.temperatura}°`;
    $('clima-cond').textContent = c.condicao;
    $('clima-dias').replaceChildren(...c.dias.map((d) => {
      const dia = criar('div', 'dia');
      const trilho = criar('div', 'trilho');
      const barra = criar('div');
      barra.style.width = `${d.chuva}%`;
      trilho.append(barra);
      dia.append(criar('div', 'n', d.nome), criar('div', 't', `${d.minima}/${d.maxima}°`), trilho, criar('div', 'c', `${d.chuva}%`));
      return dia;
    }));
  } catch (erro) {
    $('clima-cond').textContent = erro.message;
  }
}

async function atualizarLembretes() {
  try {
    const itens = await api('/lembretes');
    $('lembretes-total').textContent = String(itens.length).padStart(2, '0');
    const lista = $('lembretes');
    if (!itens.length) { lista.replaceChildren(criar('li', 'nenhum', 'Nenhum lembrete. Peça: “me lembra de…”')); return; }
    lista.replaceChildren(...itens.map((l) => {
      const li = criar('li');
      const texto = criar('span', 't', l.texto);
      texto.append(criar('span', 'f', l.falta));
      const cancelar = criar('button');
      cancelar.setAttribute('aria-label', `Cancelar lembrete ${l.texto}`);
      cancelar.innerHTML = '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>';
      cancelar.onclick = async () => { await api(`/lembretes/${l.id}`, { method: 'DELETE' }); atualizarLembretes(); };
      li.append(criar('span', 'h', l.hora), texto, cancelar);
      return li;
    }));
  } catch { /* tenta de novo na próxima volta */ }
}

function duracao(segundos) {
  const h = Math.floor(segundos / 3600), m = Math.floor((segundos % 3600) / 60), s = segundos % 60;
  return [h, m, s].map((n) => String(n).padStart(2, '0')).join(':');
}

async function atualizarTelemetria() {
  try {
    const t = await api('/telemetria');
    $('tele-cpu').textContent = `${Math.round(t.cpu)}%`;
    $('barra-cpu').style.width = `${t.cpu}%`;
    $('tele-mem').textContent = `${t.memoria_usada.toFixed(1).replace('.', ',')} / ${Math.round(t.memoria_total)} GB`;
    $('barra-mem').style.width = `${(t.memoria_usada / t.memoria_total) * 100}%`;
    if (t.uso) {
      const u = t.uso;
      $('tele-bateria').textContent = `${u.bateria}% · ${u.restantes_minuto}/${u.limite_minuto} por min`;
      $('barra-bateria').style.width = `${u.bateria}%`;
      $('barra-bateria').parentElement.classList.toggle('baixa', u.bateria <= 25);
      $('tele-tokens').textContent = `${milhar(u.tokens_hoje)} · ${u.pedidos_hoje} pedidos`;
    }
    $('tele-voz').textContent = t.voz.replace(/^(\w+-\w+)-(\w+)Neural$/, '$2 · $1');
    $('tele-online').textContent = duracao(t.online_ha);
  } catch { /* idem */ }
}

// --- configurações ------------------------------------------------------------

async function abrirConfig() {
  await preencherConfig();
  $('config-aviso').textContent = '';
  $('config').showModal();
}

async function preencherConfig() {
  const [c, v] = await Promise.all([api('/configuracoes'), api('/versoes')]);
  $('escolha-versao').replaceChildren(...v.versoes.map((opcao) => {
    const botao = criar('button', '', opcao.nome);
    botao.type = 'button';
    botao.setAttribute('aria-pressed', String(opcao.id === v.atual));
    botao.addEventListener('click', () => trocarVersao(opcao.id).catch((erro) => { $('config-aviso').textContent = erro.message; }));
    return botao;
  }));
  $('form-config').NOME_VERSAO.value = v.versoes.find((opcao) => opcao.id === v.atual).nome;
  const form = $('form-config');
  form.STARK_CIDADE.value = c.STARK_CIDADE;
  form.STARK_VOZ.value = c.STARK_VOZ;
  form.STARK_MOTOR_VOZ.value = c.STARK_MOTOR_VOZ;
  form.STARK_VOZ_PIPER.value = c.STARK_VOZ_PIPER;
  form.STARK_VOZ_XTTS.value = c.STARK_VOZ_XTTS;
  form.STARK_VOZ_FISH.value = c.STARK_VOZ_FISH;
  form.STARK_FISH_ESTILO.value = c.STARK_FISH_ESTILO;
  form.STARK_NOME_VOZ.value = c.STARK_NOME_VOZ;
  form.STARK_FISH_TEMPERATURA.value = c.STARK_FISH_TEMPERATURA;
  form.STARK_XTTS_LICENCA.checked = c.STARK_XTTS_LICENCA === '1';
  form.STARK_INTERROMPER.checked = c.STARK_INTERROMPER === '1';
  form.STARK_SENSIBILIDADE.value = c.STARK_SENSIBILIDADE;
  form.STARK_BOLINHA.checked = c.STARK_BOLINHA === '1';
  form.STARK_COR_BOLINHA.value = c.STARK_COR_BOLINHA;
  form.STARK_VOZ_ATIVA.checked = c.STARK_VOZ_ATIVA === '1';
  form.STARK_VISUAL.value = c.STARK_VISUAL;
  try {
    const inicio = await api('/inicializacao');
    form.INICIAR_COM_WINDOWS.checked = inicio.ativo;
    form.INICIAR_COM_WINDOWS.disabled = !inicio.disponivel;
    form.INICIAR_COM_WINDOWS.dataset.antes = String(inicio.ativo);
  } catch { form.INICIAR_COM_WINDOWS.disabled = true; }
}

async function salvarConfig() {
  const form = $('form-config');
  try {
    if (form.NOME_VERSAO.value.trim() !== nome) await batizar(form.NOME_VERSAO.value.trim());
    const r = await api('/configuracoes', {
      method: 'POST',
      body: JSON.stringify({
        STARK_CIDADE: form.STARK_CIDADE.value,
        STARK_VOZ: form.STARK_VOZ.value,
        STARK_MOTOR_VOZ: form.STARK_MOTOR_VOZ.value,
        STARK_VOZ_PIPER: form.STARK_VOZ_PIPER.value,
        STARK_VOZ_XTTS: form.STARK_VOZ_XTTS.value,
        STARK_VOZ_FISH: form.STARK_VOZ_FISH.value,
        STARK_FISH_ESTILO: form.STARK_FISH_ESTILO.value,
        STARK_NOME_VOZ: form.STARK_NOME_VOZ.value,
        STARK_FISH_TEMPERATURA: form.STARK_FISH_TEMPERATURA.value.replace(',', '.'),
        STARK_XTTS_LICENCA: form.STARK_XTTS_LICENCA.checked ? '1' : '0',
        STARK_INTERROMPER: form.STARK_INTERROMPER.checked ? '1' : '0',
        STARK_SENSIBILIDADE: form.STARK_SENSIBILIDADE.value.replace(',', '.'),
        STARK_BOLINHA: form.STARK_BOLINHA.checked ? '1' : '0',
        STARK_COR_BOLINHA: form.STARK_COR_BOLINHA.value,
        STARK_VOZ_ATIVA: form.STARK_VOZ_ATIVA.checked ? '1' : '0',
        STARK_VISUAL: form.STARK_VISUAL.value,
      }),
    });
    if (String(form.INICIAR_COM_WINDOWS.checked) !== form.INICIAR_COM_WINDOWS.dataset.antes) {
      await api('/inicializacao', { method: 'POST', body: JSON.stringify({ ativo: form.INICIAR_COM_WINDOWS.checked }) });
    }
    $('config-aviso').textContent = r.reiniciar.length ? 'Salvo. Reinicie o Stark para ligar/desligar a voz.' : 'Salvo.';
    aplicarVisual(form.STARK_VISUAL.value);
    atualizarClima(); atualizarTelemetria();
    if (!r.reiniciar.length) setTimeout(() => $('config').close(), 700);
  } catch (erro) {
    $('config-aviso').textContent = erro.message;
  }
}

// --- janela -------------------------------------------------------------------

function milhar(n) {
  return n >= 1e6 ? `${(n / 1e6).toFixed(1).replace('.', ',')} mi` : n.toLocaleString('pt-BR');
}

async function chamarJanela(funcao, ...args) {
  if (!window.pywebview?.api?.[funcao]) return undefined;
  const resultado = await window.pywebview.api[funcao](...args);
  if (typeof resultado === 'string' && ['normal', 'maximizada', 'tela_cheia'].includes(resultado)) {
    document.body.dataset.janela = resultado;
  }
  return resultado;
}

function prepararMoldura() {
  // Bordas para redimensionar (a janela não tem a moldura do Windows).
  document.querySelectorAll('.bordas i').forEach((borda) => {
    borda.addEventListener('mousedown', (e) => {
      if (e.button === 0) { e.preventDefault(); chamarJanela('redimensionar', borda.dataset.d); }
    });
  });
  document.querySelector('.topo').addEventListener('mousedown', (e) => {
    if (e.button === 0 && !e.target.closest('button')) chamarJanela('mover');  // arrastar a janela pela barra
  });
  document.querySelector('.topo').addEventListener('dblclick', (e) => {
    if (!e.target.closest('button')) chamarJanela('maximizar');
  });
  $('btn-maximizar').addEventListener('click', () => chamarJanela('maximizar'));
  $('btn-hud').addEventListener('click', () => chamarJanela('alternar_hud'));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'F11') { e.preventDefault(); chamarJanela('tela_cheia'); }
    if (e.key === 'Escape') {
      // Esc fecha a lista de chats; depois cala o Stark; se ele não estiver falando, sai da tela cheia
      if (!$('gaveta').hidden) mostrarChats(false);
      else if (app.classList.contains('modo-falando')) pararFala();
      else if (document.body.dataset.janela === 'tela_cheia') chamarJanela('sair_da_tela_cheia');
    }
  });
  window.addEventListener('pywebviewready', () => chamarJanela('estado_da_janela'));
}

function relogio() {
  $('relogio').textContent = new Date().toTimeString().slice(0, 8);
}

function iniciar() {
  montarNucleo();
  prepararMoldura();
  window.Holograma.iniciar($('holograma'));
  window.Cena.iniciar($('cena'), $('nucleo'));
  window.Energia.iniciar($('energia'), $('nucleo'));
  prepararVersoes();
  api('/configuracoes').then((c) => aplicarVisual(c.STARK_VISUAL)).catch(() => {});
  relogio();
  $('form').addEventListener('submit', enviar);
  $('btn-mudo-entrada').addEventListener('click', alternarMudo);
  $('nucleo').addEventListener('click', alternarMudo);
  $('btn-visual').addEventListener('click', alternarVisual);
  $('btn-config').addEventListener('click', abrirConfig);
  $('btn-mudo').addEventListener('click', alternarMudo);
  $('btn-som').addEventListener('click', alternarSom);
  $('btn-parar').addEventListener('click', pararFala);
  $('config-salvar').addEventListener('click', salvarConfig);
  $('config-esquecer').addEventListener('click', async () => { await api('/esquecer', { method: 'POST' }); $('config').close(); });
  $('btn-chats').addEventListener('click', () => mostrarChats($('gaveta').hidden));
  $('btn-fechar-chats').addEventListener('click', () => mostrarChats(false));
  $('btn-novo-chat').addEventListener('click', () => mudarChats('/chats', 'POST', true));
  $('btn-minimizar').addEventListener('click', () => chamarJanela('minimizar'));
  $('btn-fechar').addEventListener('click', () => chamarJanela('esconder'));

  atualizarEstado(); atualizarClima(); atualizarLembretes(); atualizarTelemetria();
  setInterval(relogio, 1000);
  setInterval(atualizarEstado, 700);
  setInterval(atualizarLembretes, 15000);
  setInterval(atualizarTelemetria, 3000);
  setInterval(atualizarClima, 10 * 60 * 1000);
  $('msg').focus();
}

iniciar();
