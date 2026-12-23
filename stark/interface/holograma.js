// Liga a interface ao holograma 3D (holograma/index.html, adaptado do Open Ultron).
// O holograma roda num <iframe> e recebe o estado por mensagem: idle, listening, thinking, speaking.
'use strict';

(function () {
  const ESTADOS = { parado: 'idle', ouvindo: 'listening', pensando: 'thinking', falando: 'speaking' };

  const Holograma = {
    quadro: null, ligado: false, versao: 'stark',

    iniciar(iframe) {
      this.quadro = iframe;
    },

    // Só carrega o 3D quando o visual de holograma está ativo (ele pesa na placa de vídeo).
    ligar(sim) {
      this.ligado = sim;
      const destino = sim ? `holograma/index.html?versao=${this.versao}` : 'about:blank';
      if (this.quadro.getAttribute('src') !== destino) this.quadro.setAttribute('src', destino);
    },

    definir(modo, mudo) {
      if (!this.ligado || !this.quadro.contentWindow) return;
      // Manda sempre (a cada atualização da tela): se o 3D ainda estava carregando, ele pega o estado na próxima.
      const estado = mudo ? 'idle' : (ESTADOS[modo] || 'idle');
      this.quadro.contentWindow.postMessage({ state: estado }, location.origin);
    },
  };

  window.Holograma = Holograma;
})();
