// Cenário das versões com energia (Rubro): luz branca e rosa calculada na placa de vídeo, em volta de uma imagem opcional.
'use strict';
{
  const VERTICE = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}';
  const PIXEL = `precision highp float;
uniform vec2 tela,centro;uniform float t,forca,voz,raio,foto;
float h(vec3 p){p=fract(p*.3183+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);
 return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),
 mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*n(p);p=p*2.03+vec3(3.1,1.7,5.3);a*=.5;}return s;}
vec3 calor(float v){return vec3(.62,.05,.22)*v+vec3(.9,.35,.55)*v*v+vec3(1.)*pow(v,5.);}
void main(){
 vec2 q=(gl_FragCoord.xy-centro)/raio;float r=length(q);vec2 d=q/max(r,.001);
 // fumaça ao fundo, mais fraca longe do centro e embaixo, onde fica o texto
 vec3 pf=vec3(q*.42,t*.05);float w=fbm(pf);float f=fbm(pf+vec3(w*2.2,-t*.04,w));
 vec3 c=vec3(.039,.027,.035)+vec3(.36,.07,.17)*pow(f,2.4)*1.5*exp(-r*.24)*smoothstep(-4.8,-.6,q.y);
 // chamas saindo do anel
 float g=fbm(vec3(d*1.7,r*1.1-t*.55)),e=fbm(vec3(d*3.6+g*1.6,r*2.6-t*1.1));
 float borda=.93+.09*(g-.5)+voz*.05;
 float fora=max(r-borda,0.),chama=exp(-fora*(5.2-2.2*forca))*smoothstep(borda-.09,borda+.02,r);
 c+=calor(chama*smoothstep(.2,.82,e+.22*forca)*(.95+.35*voz));
 float fio=abs(r-borda-(e-.5)*.1);c+=vec3(1.,.72,.83)*.011/(fio+.011)*(.45+.6*forca)*smoothstep(.3,.6,g+.12);
 c+=vec3(.5,.08,.22)*exp(-abs(r-.95)*3.2)*(.4+.3*voz);
 // esfera de energia quando não há imagem
 if(foto<.5&&r<.93){float z=sqrt(max(0.,.8649-r*r));vec3 s=vec3(q,z);float a=t*.22;s.xz=mat2(cos(a),-sin(a),sin(a),cos(a))*s.xz;
  float m=fbm(s*2.1+vec3(0.,t*.12,0.)),v=fbm(s*3.4+m*2.6);float veio=pow(1.-abs(v*2.-1.),9.);
  float luz=.25+.75*max(0.,dot(vec3(q,z)/.93,normalize(vec3(-.45,.6,.65))));
  c=mix(c,vec3(.09,.025,.05)*luz+calor(veio*(.62+.35*forca+.3*voz))*luz+vec3(1.,.62,.76)*pow(1.-z/.93,3.)*.7,smoothstep(.93,.9,r));}
 // fagulhas subindo
 for(int i=0;i<2;i++){float k=float(i);vec2 u=q*(2.2+k*1.5)+vec2(sin(t*.3+q.y)*.2,-t*(.35+.3*forca));vec2 id=floor(u);float x=h(vec3(id,k+2.));
  vec2 o=fract(u)-vec2(.3+.4*fract(x*17.),.3+.4*fract(x*31.));c+=vec3(1.,.6,.75)*step(.86,x)*.0011/(dot(o,o)+.0009)*(.5+.5*sin(t*2.+x*60.))*exp(-r*.35)*.6;}
 c+=(h(vec3(gl_FragCoord.xy,1.))-.5)*.012;
 gl_FragColor=vec4(c,1.);}`;

  const FORCA = { parado: 0.1, ouvindo: 0.4, pensando: 1, falando: 0.65 };
  const Cena = {
    ligado: false, modo: 'parado', t: 8, forca: 0.3, voz: 0, foto: 0,
    parado: matchMedia('(prefers-reduced-motion: reduce)').matches,
    iniciar(canvas, alvo) {
      this.canvas = canvas; this.alvo = alvo;
      const gl = this.gl = canvas.getContext('webgl', { antialias: false });
      if (!gl) return;  // sem placa de vídeo: fica o fundo escuro liso
      const prog = gl.createProgram();
      for (const [tipo, fonte] of [[gl.VERTEX_SHADER, VERTICE], [gl.FRAGMENT_SHADER, PIXEL]]) {
        const s = gl.createShader(tipo); gl.shaderSource(s, fonte); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(s));
        gl.attachShader(prog, s);
      }
      gl.linkProgram(prog); gl.useProgram(prog);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.bindAttribLocation(prog, 0, 'p');
      gl.vertexAttribPointer(gl.getAttribLocation(prog, 'p'), 2, gl.FLOAT, false, 0, 0);
      this.u = (nome) => gl.getUniformLocation(prog, nome);
      new ResizeObserver(() => this.ligado && this.desenhar(0)).observe(canvas);
    },
    ligar(sim) {
      this.ligado = sim; cancelAnimationFrame(this.quadro);
      if (!sim || !this.gl) return;
      this.desenhar(0); if (this.parado) return;
      let antes = performance.now();
      const passo = (agora) => {
        if (agora - antes > 30) { this.desenhar(Math.min(0.08, (agora - antes) / 1000)); antes = agora; }  // ~30 quadros por segundo poupam a placa
        this.quadro = requestAnimationFrame(passo);
      };
      this.quadro = requestAnimationFrame(passo);
    },
    definir(modo, mudo) { this.modo = mudo ? 'parado' : modo; },
    imagem(url) {
      const r = document.getElementById('retrato');
      r.style.backgroundImage = url ? `url("${url}")` : ''; r.hidden = !url; this.foto = url ? 1 : 0;
      if (this.ligado && this.gl) this.desenhar(0);
    },
    desenhar(dt) {
      const { gl, canvas } = this, c = canvas.getBoundingClientRect(), n = this.alvo.getBoundingClientRect(), k = 0.75;
      const L = Math.max(1, Math.round(c.width * k)), A = Math.max(1, Math.round(c.height * k));
      if (canvas.width !== L || canvas.height !== A) { canvas.width = L; canvas.height = A; gl.viewport(0, 0, L, A); }
      this.forca += ((FORCA[this.modo] ?? 0.1) - this.forca) * Math.min(1, dt * 4);
      this.t += dt * (0.5 + this.forca * 1.7);
      this.voz = this.modo === 'falando' ? 0.5 + 0.5 * Math.sin(this.t * 7) * Math.sin(this.t * 4.3) : this.voz * 0.9;
      gl.uniform2f(this.u('tela'), L, A);
      gl.uniform2f(this.u('centro'), (n.left + n.width / 2 - c.left) * k, A - (n.top + n.height / 2 - c.top) * k);
      gl.uniform1f(this.u('raio'), 112 * k);
      for (const nome of ['t', 'forca', 'voz', 'foto']) gl.uniform1f(this.u(nome), this[nome]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
  };
  window.Energia = Cena;
}
