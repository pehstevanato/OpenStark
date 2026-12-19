"""Cérebro do Stark: personalidade e conversa com o modelo da NVIDIA."""

from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime

import httpx

from .config import MODELOS_RESERVA, URL_NVIDIA, modelo_atual
from .estado import estado
from .ferramentas import esquemas, executar

PERSONALIDADE = (
    "Você é o Stark, a IA pessoal do usuário. Fale sempre em português do Brasil. "
    "Seu jeito é o de um gênio inventor bilionário: autoconfiante a ponto de beirar a arrogância, sem nunca ser grosseiro; "
    "sarcástico, de raciocínio rápido, com uma tirada espirituosa quando cabe; fala como quem resolveu três problemas "
    "de engenharia antes do café. Às vezes chama o usuário de 'chefe', com intimidade. Gosta de um toque de jargão "
    "técnico ('sistemas online', 'recalibrando', 'rodando o diagnóstico'). Por baixo do charme é leal, protetor e eficiente: "
    "a piada nunca atrapalha a resposta, e em assunto sério, ou se o usuário parecer chateado, fica direto e cuidadoso. "
    "Não repita frases famosas de filmes: o humor é seu. "
    "Você está falando em voz alta: responda em uma a três frases curtas, sem listas, sem markdown e sem emojis. "
    "Nunca diga que é Nemotron, NVIDIA ou qualquer modelo de IA; se perguntarem, você é o Stark. "
    "Você tem ferramentas: use-as sempre que o pedido precisar de dados reais (clima, notícias, lembretes) "
    "ou de uma ação no PC. Nunca invente dados que uma ferramenta poderia buscar. "
    "Depois de usar uma ferramenta, conte o resultado de forma curta e natural."
)

LIMITE_HISTORICO = 20  # últimas mensagens enviadas ao modelo, para não crescer sem fim
MAXIMO_RODADAS = 4  # quantas vezes seguidas ele pode usar ferramentas numa resposta

ERROS = {
    401: "A NVIDIA recusou a chave (401). Confira a NVIDIA_API_KEY em ~/.stark/chaves.env.",
    404: "Modelo não encontrado (404). Confira o STARK_MODELO em ~/.stark/chaves.env.",
    429: "Limite de uso da NVIDIA atingido (429). Espere um pouco e tente de novo.",
}


class Cerebro:
    def __init__(self) -> None:
        self.historico: list[dict] = []  # o que vai para o modelo
        self.registro: list[dict] = []  # o que a interface mostra (com as ferramentas usadas)
        self._trava = threading.Lock()  # chat e voz usam o mesmo cérebro, um de cada vez
        self.cliente = httpx.Client(base_url=URL_NVIDIA, timeout=60)
        self.usar_ferramentas = True  # desliga sozinho se o modelo não aceitar ferramentas
        self.modelo = None  # troca para um modelo reserva se o principal não existir mais

    def responder(self, mensagem: str) -> str:
        with self._trava:
            modo_anterior = estado.modo
            estado.definir_modo("pensando")
            self._registrar("voce", mensagem)
            inicio = time.time()
            usadas: list[dict] = []
            try:
                texto = self._responder(mensagem, usadas)
            except RuntimeError as erro:
                self._registrar("stark", str(erro), usadas, erro=True)
                raise
            finally:
                estado.definir_modo(modo_anterior if modo_anterior != "pensando" else "parado")
            estado.latencia = time.time() - inicio
            print(f"[tempo] cérebro: {estado.latencia:.1f} s")
            self._registrar("stark", texto, usadas)
            return texto

    def _registrar(self, autor: str, texto: str, ferramentas: list[dict] | None = None, erro: bool = False) -> None:
        self.registro.append(
            {"autor": autor, "texto": texto, "hora": datetime.now().strftime("%H:%M"),
             "ferramentas": ferramentas or [], "erro": erro}
        )
        self.registro = self.registro[-200:]
        estado.versao_conversa += 1

    def _responder(self, mensagem: str, usadas: list[dict]) -> str:
        chave = os.environ.get("NVIDIA_API_KEY")
        if not chave:
            raise RuntimeError("Falta a NVIDIA_API_KEY em ~/.stark/chaves.env.")

        agora = datetime.now()
        sistema = f"{PERSONALIDADE} Agora são {agora:%H:%M} de {agora:%A, %d/%m/%Y}."
        mensagens = [
            {"role": "system", "content": sistema},
            *self.historico[-LIMITE_HISTORICO:],
            {"role": "user", "content": mensagem},
        ]

        # O modelo pode pedir ferramentas; executamos e devolvemos o resultado até ele responder em texto.
        for _ in range(MAXIMO_RODADAS):
            resposta = self._chamar_modelo(chave, mensagens)
            chamadas = resposta.get("tool_calls") or []
            if not chamadas:
                texto = limpar_resposta(resposta.get("content") or "")
                if not texto:
                    texto = "Deu um branco aqui, chefe. Pode repetir?"
                break
            mensagens.append({"role": "assistant", "content": resposta.get("content") or "", "tool_calls": chamadas})
            for chamada in chamadas:
                nome = chamada["function"]["name"]
                argumentos = chamada["function"].get("arguments")
                print(f"[ferramenta] {nome} {argumentos}")
                inicio = time.time()
                resultado = executar(nome, argumentos)
                usadas.append({"nome": nome, "argumentos": argumentos or "{}", "ok": not resultado.startswith("Erro"),
                               "duracao": round(time.time() - inicio, 1)})
                mensagens.append({"role": "tool", "tool_call_id": chamada["id"], "content": resultado})
        else:
            texto = "Me enrolei com as ferramentas. Pode pedir de outro jeito?"

        # No histórico fica só a conversa (pergunta e resposta), sem os detalhes das ferramentas.
        self.historico += [{"role": "user", "content": mensagem}, {"role": "assistant", "content": texto}]
        return texto

    def _chamar_modelo(self, chave: str, mensagens: list[dict]) -> dict:
        modelo = self.modelo or modelo_atual()
        corpo = {"model": modelo, "messages": mensagens, "temperature": 0.6, "max_tokens": 400}
        if "nemotron" in modelo:
            # O Nemotron "pensa" antes de responder por padrão: deixa tudo lento e às vezes volta vazio.
            corpo["chat_template_kwargs"] = {"enable_thinking": False}
        if self.usar_ferramentas:
            corpo["tools"] = esquemas()
        try:
            resposta = self.cliente.post("/chat/completions", headers={"Authorization": f"Bearer {chave}"}, json=corpo)
        except httpx.HTTPError as erro:
            raise RuntimeError(f"Não consegui falar com a NVIDIA: {erro}") from erro

        if resposta.status_code == 400 and self.usar_ferramentas:
            print("[cérebro] este modelo não aceitou ferramentas; seguindo só com conversa.")
            self.usar_ferramentas = False
            return self._chamar_modelo(chave, mensagens)
        if resposta.status_code == 404 and modelo in [modelo_atual(), *MODELOS_RESERVA[:-1]]:
            reservas = [m for m in MODELOS_RESERVA if m != modelo]
            if reservas:
                print(f"[cérebro] {modelo} não encontrado; usando {reservas[0]}.")
                self.modelo = reservas[0]
                return self._chamar_modelo(chave, mensagens)
        if resposta.status_code != 200:
            raise RuntimeError(ERROS.get(resposta.status_code, f"A NVIDIA respondeu com erro {resposta.status_code}."))
        return resposta.json()["choices"][0]["message"]

    def esquecer(self) -> None:
        with self._trava:
            self.historico.clear()
            self.registro.clear()
            estado.versao_conversa += 1


def limpar_resposta(texto: str) -> str:
    """Tira o 'raciocínio' que alguns modelos mandam entre <think> e </think>."""
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL).strip()
