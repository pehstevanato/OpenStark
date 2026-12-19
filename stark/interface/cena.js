// Cenário do visual Núcleo: um canvas na janela inteira, atrás de tudo.
// Camadas: brilho de fundo, piso em grade, poeira, anéis grandes, partículas em órbita,
// arcos de energia e ondas de choque. Reage ao estado: ouvindo, pensando, falando, mudo.
'use strict';

(function () {
  const OURO = [227, 184, 90], VERMELHO = [211, 36, 44], GELO = [205, 231, 242], CINZA = [130, 130, 130];
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  const acaso = (a, b) => a + Math.random() * (b - a);

  const ORBITAS = [ // raio, achatamento, inclinação, velocidade, quantidade, cor
    { r: 165, k: 0.38, inc: -0.35, v: 0.5, n: 110, cor: OURO },
    { r: 225, k: 0.3, inc: 0.28, v: -0.32, n: 140, cor: VERMELHO },
    { r: 300, k: 0.22, inc: -0.12, v: 0.2, n: 170, cor: OURO },
  ];

  const Cena = {
    canvas: null, ctx: null, ligado: false, modo: 'parado', mudo: false, tempo: 0, quadro: null,
    poeira: [], particulas: [], arcos: [], ondas: [], proximoArco: 0, proximaOnda: 0,
    parado: matchMedia('(prefers-reduced-motion: reduce)').matches,

    iniciar(canvas, alvo) {
      this.canvas = canvas; this.alvo = alvo; this.ctx = canvas.getContext('2d');
      for (let i = 0; i < 240; i++) this.poeira.push({ x: Math.random(), y: Math.random(), v: acaso(0.004, 0.02), t: acaso(0.4, 1.8), f: acaso(0, 6), cor: Math.random() < 0.7 ? OURO : VERMELHO });
      for (const o of ORBITAS) for (let i = 0; i < o.n; i++) this.particulas.push({ o, a: Math.random() * Math.PI * 2, dr: acaso(-10, 10), t: acaso(0.6, 1.9), brilho: acaso(0.3, 1) });
      new ResizeObserver(() => this.ajustar()).observe(canvas);
      this.ajustar();
    },

    ajustar() {
      const r = this.canvas.getBoundingClientRect(), d = window.devicePixelRatio || 1;
      this.canvas.width = Math.max(1, r.width * d); this.canvas.height = Math.max(1, r.height * d);
      this.ctx.setTransform(d, 0, 0, d, 0, 0);
      this.L = r.width; this.A = r.height;
      if (this.parado && this.ligado) this.desenhar(0);
    },

    centro() {
      const c = this.canvas.getBoundingClientRect(), n = this.alvo.getBoundingClientRect();
      return [n.left + n.width / 2 - c.left, n.top + n.height / 2 - c.top];
    },

    ligar(sim) {
      this.ligado = sim;
      cancelAnimationFrame(this.quadro);
      if (!sim) { this.ctx.clearRect(0, 0, this.L, this.A); return; }
      if (this.parado) { this.desenhar(0); return; }
      let antes = performance.now();
      const passo = (agora) => {
        const dt = Math.min(0.05, (agora - antes) / 1000); antes = agora;
        this.tempo += dt; this.desenhar(dt);
        this.quadro = requestAnimationFrame(passo);
      };
      this.quadro = requestAnimationFrame(passo);
    },

    // Mudo não apaga a cena: ela só fica calma, como em espera (o aviso de mudo fica nos botões e leituras).
    definir(modo, mudo) { this.modo = mudo ? 'parado' : modo; this.mudo = false; },

    desenhar(dt) {
      const { ctx, L, A } = this, t = this.tempo;
      const modo = this.mudo ? 'mudo' : this.modo;
      const [cx, cy] = this.centro();
      const ritmo = { pensando: 3.2, falando: 1.3, ouvindo: 1, parado: 0.6, mudo: 0.15 }[modo];
      const cinza = modo === 'mudo';
      const cor = (c) => (cinza ? CINZA : c);
      ctx.clearRect(0, 0, L, A);

      // brilho de fundo atrás do núcleo
      const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(L, A) * 0.7);
      halo.addColorStop(0, rgba(cor(VERMELHO), cinza ? 0.05 : 0.16 + (modo === 'falando' ? 0.05 * Math.sin(t * 9) : 0)));
      halo.addColorStop(0.35, rgba(cor(VERMELHO), 0.05));
      halo.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = halo; ctx.fillRect(0, 0, L, A);

      ctx.globalCompositeOperation = 'lighter';
      this.piso(cx, t * ritmo, cor);
      this.desenharPoeira(dt * ritmo, t, cor);
      this.aneis(cx, cy, t * ritmo, cor, modo);
      this.orbitas(cx, cy, dt * ritmo, cor);
      this.energia(cx, cy, dt, t, modo, cor);
      ctx.globalCompositeOperation = 'source-over';
    },

    // piso em grade, em perspectiva, andando para a frente
    piso(cx, t, cor) {
      const { ctx, L, A } = this, horizonte = A * 0.6;
      ctx.lineWidth = 1;
      for (let i = 0; i < 14; i++) {
        const z = ((i + (t * 0.35) % 1) / 14);
        const y = horizonte + (A - horizonte) * z * z;
        ctx.strokeStyle = rgba(cor(VERMELHO), 0.16 * z * z);
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(L, y); ctx.stroke();
      }
      const vertical = ctx.createLinearGradient(0, horizonte, 0, A);
      vertical.addColorStop(0, rgba(cor(VERMELHO), 0)); vertical.addColorStop(1, rgba(cor(VERMELHO), 0.16));
      ctx.strokeStyle = vertical;
      for (let i = -16; i <= 16; i++) {
        ctx.beginPath(); ctx.moveTo(cx + i * 18, horizonte); ctx.lineTo(cx + i * 150, A); ctx.stroke();
      }
    },

    desenharPoeira(dt, t, cor) {
      const { ctx, L, A } = this;
      for (const p of this.poeira) {
        p.y -= p.v * dt; if (p.y < -0.02) { p.y = 1.02; p.x = Math.random(); }
        const a = 0.15 + 0.35 * (0.5 + 0.5 * Math.sin(t * 1.3 + p.f));
        ctx.fillStyle = rgba(cor(p.cor), a);
        ctx.fillRect(p.x * L, p.y * A, p.t, p.t);
      }
    },

    // anéis grandes e finos com marcações, girando devagar
    aneis(cx, cy, t, cor, modo) {
      const { ctx } = this;
      const lista = [[360, 0.05, [2, 10], 0.32], [430, -0.03, [40, 20, 4, 20], 0.22], [520, 0.02, [1, 14], 0.2]];
      for (const [r, v, traco, alfa] of lista) {
        ctx.save(); ctx.translate(cx, cy); ctx.rotate(t * v); ctx.setLineDash(traco);
        ctx.strokeStyle = rgba(cor(OURO), alfa); ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
      }
      ctx.setLineDash([]);
    },

    // partículas em órbitas inclinadas, com rastro
    orbitas(cx, cy, dt, cor) {
      const { ctx } = this;
      for (const p of this.particulas) {
        const o = p.o, a0 = p.a;
        p.a += o.v * dt * (1 + (p.brilho - 0.5) * 0.4);
        const pos = (a) => {
          const x = Math.cos(a) * (o.r + p.dr), y = Math.sin(a) * (o.r + p.dr) * o.k;
          return [cx + x * Math.cos(o.inc) - y * Math.sin(o.inc), cy + x * Math.sin(o.inc) + y * Math.cos(o.inc), Math.sin(a)];
        };
        const [x1, y1, frente] = pos(p.a), [x0, y0] = pos(a0 - o.v * 0.06);
        const a = p.brilho * (0.25 + 0.55 * (frente * 0.5 + 0.5));
        ctx.strokeStyle = rgba(cor(o.cor), a * 0.5); ctx.lineWidth = p.t;
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
        ctx.fillStyle = rgba(cor(o.cor), a); ctx.fillRect(x1 - p.t / 2, y1 - p.t / 2, p.t + 0.4, p.t + 0.4);
      }
    },

    // arcos elétricos saindo do núcleo e ondas de choque quando fala
    energia(cx, cy, dt, t, modo, cor) {
      const { ctx } = this;
      if (modo !== 'mudo' && t > this.proximoArco) {
        const ang = Math.random() * Math.PI * 2, ate = acaso(150, 310);
        const pontos = [];
        for (let i = 0; i <= 12; i++) {
          const r = 70 + (ate - 70) * (i / 12), desvio = i && i < 12 ? acaso(-0.12, 0.12) : 0;
          pontos.push([cx + Math.cos(ang + desvio) * r, cy + Math.sin(ang + desvio) * r * 0.75]);
        }
        this.arcos.push({ pontos, vida: 1, cor: Math.random() < 0.5 ? GELO : OURO });
        this.proximoArco = t + (modo === 'pensando' ? acaso(0.08, 0.25) : acaso(0.8, 2.2));
      }
      for (const arco of this.arcos) {
        ctx.strokeStyle = rgba(cor(arco.cor), 0.7 * arco.vida); ctx.lineWidth = 1.2;
        ctx.beginPath(); arco.pontos.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke();
        arco.vida -= dt * 3.5;
      }
      this.arcos = this.arcos.filter((a) => a.vida > 0);

      if (modo === 'falando' && t > this.proximaOnda) { this.ondas.push({ r: 80, vida: 1 }); this.proximaOnda = t + acaso(0.25, 0.45); }
      for (const o of this.ondas) {
        ctx.strokeStyle = rgba(cor(VERMELHO), 0.45 * o.vida); ctx.lineWidth = 2;
        ctx.beginPath(); ctx.ellipse(cx, cy, o.r, o.r * 0.92, 0, 0, Math.PI * 2); ctx.stroke();
        o.r += dt * 260; o.vida -= dt * 0.9;
      }
      this.ondas = this.ondas.filter((o) => o.vida > 0);
    },
  };

  window.Cena = Cena;
})();
