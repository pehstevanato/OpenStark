// A bolinha do canto da tela: mostra o estado do Stark.
// Um clique silencia (ou volta) o microfone, dois cliques abrem o Stark, arrastar muda de lugar, botão direito abre o menu.
const MODOS = ['parado', 'ouvindo', 'pensando', 'falando'];

// Com a voz ligada o Stark fica o tempo todo "ouvindo" (microfone aberto esperando o "Stark"): isso é a espera.
// A bolinha só fica azul enquanto alguém está falando de verdade. "parado" é a voz desligada.
function aparencia(e) {
  if (!MODOS.includes(e.modo)) return 'parado';
  if (e.modo === 'ouvindo') return e.captando ? 'ouvindo' : 'espera';
  return e.modo;
}
const LIMITE_ARRASTO = 4; // pixels de mouse movido até contar como arrasto (e não como clique)
const ESPERA_DUPLO = 280; // ms: um segundo clique dentro desse tempo é o duplo clique

async function atualizar() {
  try {
    const r = await fetch('/estado');
    if (!r.ok) throw new Error(r.status);
    const e = await r.json();
    document.body.dataset.modo = aparencia(e);
    document.documentElement.dataset.versao = e.versao;
    document.body.title = `${e.nome} · clique para abrir, arraste para mover`;
    document.body.dataset.cor = ['dourado', 'vermelho'].includes(e.cor_bolinha) ? e.cor_bolinha : 'misto';
    document.body.classList.toggle('mudo', Boolean(e.mudo));
    document.body.classList.remove('sem-sinal');
  } catch {
    document.body.classList.add('sem-sinal');
  }
}

function chamar(nome) {
  window.pywebview?.api?.[nome]?.();
}

let inicio = null;
let arrastou = false;
let esperando = null; // o primeiro clique espera para ver se vem um segundo

document.addEventListener('mousedown', (e) => {
  if (e.button !== 0) return;
  inicio = { x: e.screenX, y: e.screenY };
  arrastou = false;
});
document.addEventListener('mousemove', (e) => {
  if (!inicio || arrastou) return;
  if (Math.hypot(e.screenX - inicio.x, e.screenY - inicio.y) > LIMITE_ARRASTO) {
    arrastou = true;
    chamar('mover');
  }
});
document.addEventListener('mouseup', () => {
  if (inicio && !arrastou) {
    if (esperando) {  // segundo clique: duplo clique abre o Stark e cancela o "mutar" do primeiro
      clearTimeout(esperando);
      esperando = null;
      chamar('abrir');
    } else {
      esperando = setTimeout(() => { esperando = null; chamar('mutar'); }, ESPERA_DUPLO);
    }
  }
  inicio = null;
});
document.addEventListener('mouseleave', () => { inicio = null; });
document.addEventListener('contextmenu', (e) => {
  e.preventDefault();
  clearTimeout(esperando);
  esperando = null;
  chamar('menu');
});

atualizar();
setInterval(atualizar, 500);
