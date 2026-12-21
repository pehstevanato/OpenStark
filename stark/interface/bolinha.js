// A bolinha do canto da tela: mostra o estado do Stark; clicar abre a janela, arrastar muda de lugar.
const MODOS = ['parado', 'ouvindo', 'pensando', 'falando'];
const LIMITE_ARRASTO = 4; // pixels de mouse movido até contar como arrasto (e não como clique)

async function atualizar() {
  try {
    const r = await fetch('/estado');
    if (!r.ok) throw new Error(r.status);
    const e = await r.json();
    document.body.dataset.modo = MODOS.includes(e.modo) ? e.modo : 'parado';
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
  if (inicio && !arrastou) chamar('abrir');
  inicio = null;
});
document.addEventListener('mouseleave', () => { inicio = null; });

atualizar();
setInterval(atualizar, 500);
